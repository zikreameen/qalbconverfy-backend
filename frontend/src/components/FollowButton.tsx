"use client";

import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";
import { useT } from "@/lib/i18n";

export function FollowButton({
  mehfilId,
  initialFollowing,
  initialRequested,
}: {
  mehfilId: string;
  initialFollowing: boolean;
  initialRequested: boolean;
}) {
  const { t } = useT();
  const [following, setFollowing] = useState(initialFollowing);
  const [requested, setRequested] = useState(initialRequested);
  const [busy, setBusy] = useState(false);

  async function toggle() {
    if (busy) return;
    setBusy(true);
    try {
      if (following || requested) {
        await api(`/api/v1/mehfils/${mehfilId}/follow`, { method: "DELETE" });
        setFollowing(false);
        setRequested(false);
      } else {
        const result = await api<{ state: string }>(`/api/v1/mehfils/${mehfilId}/follow`, {
          method: "POST",
        });
        setFollowing(result.state === "accepted");
        setRequested(result.state === "pending");
      }
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.error.status === 401) {
        window.location.href = "/login";
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={busy}
      className={`rounded-full px-5 py-2 text-sm transition disabled:opacity-50 ${
        following || requested
          ? "border border-line bg-white text-ink"
          : "bg-rose text-ivory hover:brightness-95"
      }`}
    >
      {following ? t.following : requested ? t.requested : t.follow}
    </button>
  );
}
