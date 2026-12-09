from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, EmailStr
from typing import Optional
import bcrypt
from db_utils import get_the_user_collection
import jwt
from datetime import datetime, timedelta
from fastapi import Header, Request
import os
from dotenv import load_dotenv
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from google.auth.exceptions import GoogleAuthError

# Load environment variables
load_dotenv()

# User schema for request validation
class UserSignup(BaseModel):
    firstName: str
    lastName: str
    phone: str
    email: EmailStr
    password: str
    accountType: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class GoogleAuthRequest(BaseModel):
    credential: str
    accountType: Optional[str] = None

auth_router = APIRouter()

# JWT Config
SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("JWT_SECRET_KEY environment variable not set. Please check your .env file.")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")

def get_current_user(Authorization: str = Header(...)):
    if not Authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authorization header.")
    token = Authorization.split(" ", 1)[1]
    payload = verify_token(token)
    return payload

@auth_router.post("/signup")
def signup(user: UserSignup):
    users = get_the_user_collection()
    if users.find_one({"email": user.email}):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered.")
    hashed_pw = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt())
    user_dict = user.dict()
    user_dict["password"] = hashed_pw.decode('utf-8')
    users.insert_one(user_dict)
    return {"message": "User signed up successfully!"}

def _build_token_response(db_user: dict) -> dict:
    token_data = {
        "sub": db_user["email"],
        "user_id": str(db_user.get("_id")),
        "accountType": db_user.get("accountType", "user"),
        "firstName": db_user.get("firstName"),
        "lastName": db_user.get("lastName"),
    }
    access_token = create_access_token(token_data)
    return {"access_token": access_token, "token_type": "bearer"}

@auth_router.post("/login")
def login(user: UserLogin):
    users = get_the_user_collection()
    db_user = users.find_one({"email": user.email})
    if not db_user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not db_user.get("password"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account uses Google Sign-In. Please continue with Google.",
        )
    if not bcrypt.checkpw(user.password.encode('utf-8'), db_user["password"].encode('utf-8')):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    return _build_token_response(db_user)

@auth_router.post("/auth/google")
def google_auth(payload: GoogleAuthRequest):
    google_client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not google_client_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google OAuth is not configured on the server.",
        )

    try:
        idinfo = google_id_token.verify_oauth2_token(
            payload.credential,
            google_requests.Request(),
            google_client_id,
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google token.",
        )
    except GoogleAuthError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to verify Google token right now. Please try again.",
        )

    email = idinfo.get("email")
    if not email or not idinfo.get("email_verified"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified.",
        )

    users = get_the_user_collection()
    db_user = users.find_one({"email": email})

    if not db_user:
        account_type = payload.accountType if payload.accountType in ("admin", "user") else "user"
        first_name = idinfo.get("given_name") or idinfo.get("name") or email.split("@")[0]
        last_name = idinfo.get("family_name") or ""
        new_user = {
            "firstName": first_name,
            "lastName": last_name,
            "phone": "",
            "email": email,
            "password": None,
            "accountType": account_type,
            "auth_provider": "google",
            "google_sub": idinfo.get("sub"),
            "picture": idinfo.get("picture"),
        }
        result = users.insert_one(new_user)
        new_user["_id"] = result.inserted_id
        db_user = new_user
    elif not db_user.get("google_sub"):
        users.update_one(
            {"_id": db_user["_id"]},
            {
                "$set": {
                    "google_sub": idinfo.get("sub"),
                    "picture": idinfo.get("picture"),
                }
            },
        )

    return _build_token_response(db_user)

@auth_router.get("/me")
def read_users_me(current_user: dict = Depends(get_current_user)):
    return {"user": current_user} 