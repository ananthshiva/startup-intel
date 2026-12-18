# startup-intel for Chrome

Click the toolbar button on a job posting (LinkedIn, Naukri, or a company's own
careers page), or on a company's LinkedIn page. The extension reads the role title and company name on screen and:

- if startup-intel covers the company, shows its sourced brief (with its
  Verified/Reported label and quote), the same role on startup-intel if the
  company's public board lists it, and a link to the full brief;
- if not, offers **Add to startup-intel**, which opens the site's add page
  pre-filled. After you confirm there, startup-intel finds the company's website
  and public job board, builds its brief and looks for the role
  (`fetchers/process_requests.py`, started at once, with an hourly backstop). The page shows the progress.

The company name is editable in case the extension guessed wrong.

On a company's LinkedIn page (`linkedin.com/company/<name>/`, or its About tab
when you're signed in) it reads the About details instead: founded, company
size, headquarters, industry, specialties and website. If startup-intel covers
the company, **Save to its brief** sends them with the page's link. startup-intel
checks they belong to that company (the LinkedIn website must be the company's
own domain, or, when it lists none, the name must match) and shows them on the
brief as **Reported**, with the LinkedIn page as the source
(`fetchers/process_page_facts.py`). Signed in, LinkedIn's main company page has
no About details, so the popup links to the About tab.

## Privacy

- It reads a page only when you click the button (`activeTab`), and only the tab you are on. It never fetches, scrolls or clicks anything on LinkedIn or Naukri.
- On a job page it reads only the role title and company name, not the job description.
- The lookup sends the company name, the careers site's domain and the role title. Adding a company also sends the careers page URL, but never a LinkedIn or Naukri job link.
- On a LinkedIn company page it reads the company's name and About details. The lookup sends the name and website domain; only **Save** sends the details and the company page's link (a company's public page, never anything about you or a job you viewed).

## Install (developer mode)

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and choose this `extension/` folder.
3. Pin the extension, open a job posting, and click it.

Settings lets you point the extension at a preview or local copy of the site.

## Tests

    node --test extension/test/parse.test.mjs   # reading rules
    node extension/test/e2e.mjs [screenshot-dir] # loads the extension in Chromium against sample pages

The end-to-end test needs Playwright with Chromium. It loads a copy of the
extension with host access added, since `activeTab` is only granted by a real click.
