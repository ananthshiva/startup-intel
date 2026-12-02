import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "startup-intel", template: "%s · startup-intel" },
  description: "Know the startup before you apply. Sourced, labelled research on Indian startups, whether or not they are hiring.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f7f8fa" },
    { media: "(prefers-color-scheme: dark)", color: "#111317" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="site">
          <div className="wrap">
            <a href="/" className="brand" aria-label="startup-intel home">
              <span className="brand-mark" aria-hidden>
                si
              </span>
              <span className="brand-text">startup-intel</span>
            </a>
            <span className="tag">Know the startup before you apply</span>
            <nav className="nav">
              <a href="/">Startups</a>
              <a href="/startups">By city</a>
              <a href="/add">Add a startup</a>
              <a href="/resume">Your resume</a>
              <a href="/ai-key">AI key</a>
              <a className="nav-gh" href="https://github.com/ananthshiva/startup-intel">GitHub</a>
            </nav>
          </div>
        </header>
        <main>{children}</main>
        <footer className="site">
          <div className="wrap">
            <span>Every fact shows its source and one of four labels. Free and open source.</span>
            <a href="https://github.com/ananthshiva/startup-intel">Code on GitHub</a>
          </div>
        </footer>
      </body>
    </html>
  );
}
