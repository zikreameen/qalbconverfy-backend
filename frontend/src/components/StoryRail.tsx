import Link from "next/link";

import type { Content } from "@/lib/api";

export function StoryRail({ stories }: { stories: Content[] }) {
  if (!stories.length) return null;
  return (
    <section aria-label="Stories" className="social-card px-3 py-3">
      <ul className="flex gap-3 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {stories.slice(0, 12).map((story) => (
          <li key={story.id} className="shrink-0">
            <Link href={`/p/${story.id}`} className="flex w-[68px] flex-col items-center gap-1.5">
              <span className="brand-ring grid h-[62px] w-[62px] place-items-center rounded-full">
                <span className="grid h-[56px] w-[56px] place-items-center overflow-hidden rounded-full bg-white text-sm font-semibold text-ink">
                  {story.mehfil.avatar_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={story.mehfil.avatar_url} alt="" className="h-full w-full object-cover" />
                  ) : (
                    story.mehfil.name.slice(0, 1).toUpperCase()
                  )}
                </span>
              </span>
              <span className="w-full truncate text-center text-[11px] text-muted">
                {story.mehfil.handle}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
