# startup-intel for Chrome

Click the toolbar button on a job posting (LinkedIn, Naukri, or a company's own
careers page) and the extension shows:

- the role and company it read from the page (the company is editable if it guessed wrong),
- the company's sourced brief from startup-intel, with its Verified/Reported label and quote, and a link to the full brief,
- the same role on startup-intel, if the company's public board lists it,
- the skills the posting asks for, split into required and nice to have, each with the line of the posting it came from,
- what to highlight, from the same templates as the site's role page,
- which of those skills your resume mentions, if you saved your resume in Settings.

## Privacy

- It reads a page only when you click the button (`activeTab`), and only the tab you are on. It has no access to any site otherwise, and never fetches, scrolls or clicks anything on LinkedIn or Naukri.
- Skills, advice and resume matching run inside the extension. The job text never leaves the browser.
- The only request it makes is to startup-intel's `/api/lookup`, with the company name, the careers site's domain and the role title.
- Your resume is kept in the extension's local storage on this device, and never sent anywhere.

## Install (developer mode)

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and choose this `extension/` folder.
3. Pin the extension, open a job posting, and click it.

Settings lets you paste your resume text and point the extension at a preview or local copy of the site.

## How it reads a page

`extract.js` is injected on click and returns what is on screen: any schema.org
`JobPosting` (most careers pages and Naukri publish one), LinkedIn's and Naukri's
visible job panel, and the page's heading, title and main text as a fallback.
`lib/parse.js` turns that into a role, company candidates and skills. Skills come
from a fixed list in `lib/skills.js` plus any skills the poster tagged; nothing is
generated, so a skill only appears if its name is in the posting.

## Tests

    node --test extension/test/parse.test.mjs   # parsing rules
    node extension/test/e2e.mjs [screenshot-dir] # loads the extension in Chromium against sample pages

The end-to-end test needs Playwright with Chromium. It loads a copy of the
extension with host access added, since `activeTab` is only granted by a real click.
