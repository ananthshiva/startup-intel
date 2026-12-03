import type { Metadata } from "next";
import KeySettings from "./KeySettings";

export const metadata: Metadata = { title: "Your AI key" };

export default function AiKeyPage() {
  return (
    <article>
      <h1>Use your own AI key</h1>
      <p className="lead">
        startup-intel runs on Gemini&apos;s free tier, which covers only about 15 full company profiles a day. With your
        own key from Anthropic (Claude), OpenAI (GPT) or Google (Gemini), companies you add and roles you open get their
        AI work done straight away, on your account.
      </p>
      <section>
        <h2>Your key stays in this browser</h2>
        <ul className="bullets">
          <li>It is kept in this browser only, like your resume, and you can remove it at any time.</li>
          <li>
            It is sent only to its own provider&apos;s API (Anthropic, OpenAI or Google), directly from this page. It
            never reaches our server or logs.
          </li>
          <li>
            We receive only the model&apos;s answer. Before anything is published, we fetch the source ourselves and
            keep only items whose quote is in it and whose words are the source&apos;s own. Results show they came from
            a visitor&apos;s key.
          </li>
          <li>It is used only when you press a &ldquo;with your key&rdquo; button, or when you add a company.</li>
        </ul>
      </section>
      <section>
        <h2>Your key</h2>
        <p className="muted small">Paste a key from any of these. We tell which one it is from how it starts.</p>
        <ul className="bullets small">
          <li>
            <strong>Anthropic</strong>:{" "}
            <a href="https://console.anthropic.com/settings/keys" rel="noopener" target="_blank">
              Claude Console ↗
            </a>
            . Paid per use: each run costs your account a few cents (up to about ten for a large company site).
          </li>
          <li>
            <strong>OpenAI</strong>:{" "}
            <a href="https://platform.openai.com/api-keys" rel="noopener" target="_blank">
              OpenAI Platform ↗
            </a>
            . Paid per use, usually a few cents a run.
          </li>
          <li>
            <strong>Google Gemini</strong>:{" "}
            <a href="https://aistudio.google.com/apikey" rel="noopener" target="_blank">
              Google AI Studio ↗
            </a>
            . Free. A key from a Google project without billing turned on can&apos;t be charged: when its free quota
            runs out, requests simply stop until the next day. On the free tier Google may use what you send to improve
            its models.
          </li>
        </ul>
        <p className="muted small">
          Whichever you use, what we send it is only public company pages, funding headlines and job postings, never
          your resume. Set a spending limit on paid accounts if you want a hard cap.
        </p>
        <KeySettings />
      </section>
    </article>
  );
}
