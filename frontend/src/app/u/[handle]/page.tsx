import { notFound } from "next/navigation";

import { FollowButton } from "@/components/FollowButton";
import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content, type Page } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

type Profile = {
  status: string;
  mehfil_id: string;
  handle: string;
  name: string;
  bio: string;
  avatar_url: string | null;
  links: { label: string; url: string }[];
  visibility: string;
  followers_count: number;
  following_count: number;
  is_monetized: boolean;
  subdomain_url: string | null;
  profile_url: string;
};

type Relationship = { is_following: boolean; is_follow_requested: boolean };

export default async function ProfilePage({ params }: { params: Promise<{ handle: string }> }) {
  const { handle } = await params;
  const { cookieHeader, user } = await viewer();

  const profile = await serverApi<Profile>(
    `/api/v1/mehfils/by-handle/${encodeURIComponent(handle)}`,
    cookieHeader,
  );
  if (!profile || profile.status !== "active") notFound();

  const [content, relationship] = await Promise.all([
    serverApi<Page<Content>>(`/api/v1/mehfils/${profile.mehfil_id}/content`, cookieHeader),
    serverApi<Relationship>(`/api/v1/mehfils/${profile.mehfil_id}/relationship`, cookieHeader),
  ]);

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <header className="rounded-2xl border border-line bg-white p-5 shadow-card">
          <div className="flex items-start gap-4">
            <div className="grid h-16 w-16 place-items-center rounded-full bg-parchment text-xl font-semibold">
              {profile.name.slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <h1 className="font-display text-2xl leading-tight">{profile.name}</h1>
              <p className="text-sm text-inkSoft/70">
                @{profile.handle}
                {profile.visibility === "private" ? " · private" : ""}
                {profile.is_monetized ? " · monetized" : ""}
              </p>
              {profile.bio ? <p className="mt-2 text-sm text-inkSoft">{profile.bio}</p> : null}
              <p className="mt-2 text-xs text-inkSoft/70">
                {profile.followers_count} followers · {profile.following_count} following
              </p>
            </div>
            {user ? (
              <FollowButton
                mehfilId={profile.mehfil_id}
                initialFollowing={relationship?.is_following ?? false}
                initialRequested={relationship?.is_follow_requested ?? false}
              />
            ) : null}
          </div>
          {profile.links?.length ? (
            <ul className="mt-3 flex flex-wrap gap-2 text-xs">
              {profile.links.map((link) => (
                <li key={link.url}>
                  <a
                    href={link.url}
                    rel="noopener noreferrer nofollow"
                    target="_blank"
                    className="rounded-full bg-parchment px-2.5 py-1 text-inkSoft hover:bg-line"
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
          ) : null}
        </header>

        <section className="mt-6 space-y-4">
          {content?.results?.length ? (
            content.results.map((item) => <PostCard key={item.id} content={item} />)
          ) : (
            <p className="rounded-2xl border border-dashed border-line bg-white/60 p-10 text-center text-sm text-inkSoft">
              Is Mehfil ne abhi kuch publish nahi kiya.
            </p>
          )}
        </section>
      </main>
    </div>
  );
}
