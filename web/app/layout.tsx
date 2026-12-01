import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "startup-intel", template: "%s · startup-intel" },
  description: "Know the startup before you apply. Sourced, labelled research on Indian startups that are hiring.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="site">
          <a href="/" className="brand">startup-intel</a>
          <span className="tag">Know the startup before you apply</span>
        </header>
        <main>{children}</main>
        <footer className="site">
          Every fact shows its source and one of four labels. Free and open source.{" "}
          <a href="https://github.com/ananthshiva/startup-intel">Code</a>
        </footer>
      </body>
    </html>
  );
}
