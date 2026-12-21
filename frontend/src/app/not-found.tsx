import Link from "next/link";

export default function NotFound() {
  return (
    <main className="social-page mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-6 text-center">
      <p className="bg-brand bg-clip-text text-6xl font-extrabold text-transparent">404</p>
      <h1 className="mt-3 text-2xl font-extrabold tracking-tight">Ye page kahin kho gaya</h1>
      <p className="mt-2 text-sm text-muted">
        Shayad Mehfil delete ho gaya, ya link galat hai.
      </p>
      <Link href="/home" className="btn-brand mt-6 rounded-xl px-6 py-2.5 text-sm font-semibold">
        Feed par wapas
      </Link>
    </main>
  );
}
