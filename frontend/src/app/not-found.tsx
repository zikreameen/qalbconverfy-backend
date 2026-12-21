import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-6 text-center">
      <p className="font-display text-6xl text-rose">404</p>
      <h1 className="mt-3 font-display text-2xl">Ye page kahin kho gaya</h1>
      <p className="mt-2 text-sm text-inkSoft">
        Shayad Mehfil delete ho gaya, ya link galat hai.
      </p>
      <Link href="/home" className="mt-6 rounded-full bg-ink px-6 py-2.5 text-sm text-ivory">
        Feed par wapas
      </Link>
    </main>
  );
}
