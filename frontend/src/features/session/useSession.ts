"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api/client";

const sessionKey = ["session"] as const;

export function useSession() {
  return useQuery({
    queryKey: sessionKey,
    queryFn: api.session.current,
    retry: (count, err) => !(err instanceof ApiError && err.status === 401) && count < 2,
    staleTime: 5 * 60_000,
  });
}

export function useSignIn() {
  const qc = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: api.session.signIn,
    onSuccess: (user) => {
      qc.clear(); // never show the previous account's cached cases
      qc.setQueryData(sessionKey, user);
      router.push("/");
    },
  });
}

export function useSignOut() {
  const qc = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: api.session.signOut,
    onSettled: () => {
      qc.clear(); // private case caches are dropped on logout
      router.push("/sign-in");
    },
  });
}
