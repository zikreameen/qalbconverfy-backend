import Link from "next/link";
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
  profile_url: string;
};

type Relationship = { is_following: boolean; is_follow_requested: boolean };

export default async function ProfilePage({ params }: { params: Promise<{ handle: string }> }) {
  const { handle } = await params;
  const { cookieHeader, user } = await viewer();

  const profile = await serverApi<Profile>(`/api/v1/mehfils/by-handle/${encodeURIComponent(handle)}`, cookieHeader);
  if (!profile || profile.status !== "active") notFound();

  const [content, relationship] = await Promise.all([
    serverApi<Page<Content>>(`/api/v1/mehfils/${profile.mehfil_id}/content`, cookieHeader),
    serverApi<Relationship>(`/api/v1/mehfils/${profile.mehfil_id}/relationship`, cookieHeader),
  ]);

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <section className="social-card overflow-hidden">
          <div className="h-28 bg-brand-soft" />
          <div className="-mt-12 px-4 pb-5 sm:px-5">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <span className="brand-ring grid h-24 w-24 place-items-center rounded-full">
                <span className="grid h-[88px] w-[88px] place-items-center overflow-hidden rounded-full bg-white text-2xl font-extrabold">
                  {profile.avatar_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={profile.avatar_url} alt="" className="h-full w-full object-cover" />
                  ) : (
                    profile.name.slice(0, 1).toUpperCase()
                  )}
                </span>
              </span>
              {user ? (
                <FollowButton
                  mehfilId={profile.mehfil_id}
                  initialFollowing={relationship?.is_following ?? false}
                  initialRequested={relationship?.is_follow_requested ?? false}
                />
              ) : null}
            </div>

            <h1 className="mt-3 text-xl font-extrabold tracking-tight">{profile.name}</h1>
            <p className="text-sm text-muted">
              @{profile.handle}
              {profile.visibility === "private" ? " · private" : ""}
              {profile.is_monetized ? " · monetized" : ""}
            </p>
            {profile.bio ? <p className="mt-2 text-sm leading-relaxed">{profile.bio}</p> : null}

            <p className="mt-3 flex gap-5 text-sm">
              <span><strong>{profile.followers_count}</strong> <span className="text-muted">followers</span></span>
              <span><strong>{profile.following_count}</strong> <span className="text-muted">following</span></span>
            </p>

            {profile.links?.length ? (
              <ul className="mt-3 flex flex-wrap gap-2 text-xs">
                {profile.links.map((link) => (
                  <li key={link.url}>
                    <a href={link.url} rel="noopener noreferrer nofollow" target="_blank" className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-600 hover:bg-slate-200">
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        </section>

        <nav className="my-3 flex gap-1.5">
          <span className="btn-brand rounded-xl px-3.5 py-1.5 text-sm font-medium">Posts</span>
          <Link href={`/u/${profile.handle}?kind=video`} className="btn-ghost rounded-xl px-3.5 py-1.5 text-sm">Videos</Link>
          <Link href={`/u/${profile.handle}?kind=loop`} className="btn-ghost rounded-xl px-3.5 py-1.5 text-sm">Loops</Link>
        </nav>

        <div className="space-y-3">
          {content?.results?.length ? (
            content.results.map((item) => <PostCard key={item.id} content={item} />)
          ) : (
            <p className="social-card p-10 text-center text-sm text-muted">Is Mehfil ne abhi kuch publish nahi kiya.</p>
          )}
        </div>
      </main>
    </div>
  );
}
