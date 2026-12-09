"use client";

import React, { useState } from "react";
import { GoogleLogin, CredentialResponse } from "@react-oauth/google";
import axios from "axios";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";

interface GoogleSignInButtonProps {
  accountType?: "admin" | "user" | null;
  text?: "signin_with" | "signup_with" | "continue_with";
  onError?: (message: string) => void;
  onSuccess?: (message: string) => void;
}

const GoogleSignInButton: React.FC<GoogleSignInButtonProps> = ({
  accountType = null,
  text = "continue_with",
  onError,
  onSuccess,
}) => {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const router = useRouter();
  const hasClientId = Boolean(process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID);

  const handleGoogleSuccess = async (credentialResponse: CredentialResponse) => {
    if (!credentialResponse.credential) {
      onError?.("No credential returned from Google. Please try again.");
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await axios.post(
        `${process.env.NEXT_PUBLIC_API_URL}/auth/google`,
        {
          credential: credentialResponse.credential,
          ...(accountType ? { accountType } : {}),
        }
      );

      if (response.data.access_token) {
        localStorage.setItem("token", response.data.access_token);
        onSuccess?.("Login successful!");
        router.push("/home");
      } else {
        onError?.("No token received from server.");
      }
    } catch (err: unknown) {
      if (axios.isAxiosError(err)) {
        onError?.(
          err.response?.data?.detail ||
            err.response?.data?.message ||
            "Google sign-in failed. Please try again."
        );
      } else {
        onError?.("Google sign-in failed. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!hasClientId) {
    return (
      <button
        type="button"
        onClick={() =>
          onError?.(
            "Google Sign-In is not configured yet (missing NEXT_PUBLIC_GOOGLE_CLIENT_ID)."
          )
        }
        className="flex w-full items-center justify-center gap-2 rounded-lg border border-gray-600/60 bg-gray-900/60 px-4 py-2.5 text-sm font-medium text-gray-300 transition-colors hover:border-gray-500 hover:text-white"
      >
        Continue with Google
      </button>
    );
  }

  return (
    <div className="flex w-full flex-col items-center">
      {isSubmitting ? (
        <div className="flex w-full items-center justify-center gap-2 rounded-lg border border-gray-600/60 bg-gray-900/60 py-2.5 text-sm text-gray-300">
          <Loader2 size={16} className="animate-spin" />
          Signing in with Google…
        </div>
      ) : (
        <GoogleLogin
          onSuccess={handleGoogleSuccess}
          onError={() =>
            onError?.("Google sign-in was cancelled or failed. Please try again.")
          }
          theme="filled_black"
          size="large"
          shape="rectangular"
          text={text}
        />
      )}
    </div>
  );
};

export default GoogleSignInButton;
