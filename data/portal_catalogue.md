# Where each UCI school's faculty list comes from

Checked on 2026-12-22 by reading each site's robots.txt and its pages.
Research content is solved by OpenAlex; names and official emails have to come from UCI.

## Sources that cover more than one school

| Source | Gives | Allowed? |
|---|---|---|
| [General Catalogue faculty list](https://catalogue.uci.edu/faculty/) | Every listed faculty member's name, title and departments, on one page (2,489 people). No emails. | Yes |
| [Faculty Profile System](https://faculty.uci.edu/about) | Name, post and email, one search per person. UCI describes it as a way for students and others to find and contact faculty. Faculty add themselves, so it has roughly half of them. | Yes. No robots.txt. Use name searches only: a department search took over 50 seconds. |
| Campus directory, directory.uci.edu | Everyone's email | **No.** robots.txt closes the whole site to bots. |

## Schools

"Catalogue + ..." means `backend/pipeline/roster/adapters/catalogue.py`: names from the
Catalogue, emails from the page named, then from the Faculty Profile System.

| School | Source | Notes |
|---|---|---|
| Physical Sciences | Own adapter | WP REST `/wp/v2/fprofile` on ps.uci.edu, email in `acf.fprofile_cinfo`. |
| Biological Sciences | Own adapter | `/wp-json/ucibiosci/v1/faculty` on www.bio.uci.edu returns HTML cards with title, department and email. |
| Information & Computer Sciences | Catalogue + Profile System only | **ics.uci.edu is off limits.** Its robots.txt tells Claude's crawler to stay out and closes `/people` to every bot. To fill the missing emails, ask the school for a list. |
| Engineering | Catalogue + [directory](https://engineering.uci.edu/directory/index.php) | One HTML table with emails. |
| Social Sciences | Catalogue + [directory](https://www.socsci.uci.edu/faculty-directory.php) | One HTML table with emails. |
| Business (Merage) | Catalogue + [directory](https://merage.uci.edu/research-faculty/faculty-directory/index.html) | One HTML table with emails. |
| Social Ecology | Catalogue + [directory](https://socialecology.uci.edu/faculty) | One page of cards with emails. |
| Education | Catalogue + Profile System only | robots.txt closes `/our-faculty.html` and `/faculty.html`. |
| Humanities | Catalogue + a `/core-faculty` page per department | The school-wide faculty page has no emails. |
| Arts (Claire Trevor) | Catalogue + [people page](https://www.arts.uci.edu/people) | One HTML table with emails. |
| Law | Catalogue + [faculty page](https://www.law.uci.edu/faculty/) | Emails end in `law.uci.edu`. |
| Public Health | Catalogue + [faculty page](https://publichealth.uci.edu/about/our-faculty/) | Cards with emails. |
| Pharmacy | Catalogue + [faculty page](https://pharmsci.uci.edu/about/our-faculty/) | Cards with emails; same plugin as Public Health. |
| Nursing | Catalogue + Profile System only | The faculty page shows no emails. |
| Medicine | Catalogue + Profile System only | The school's directory has 199 pages and no emails. |

## Who is left out

- Emeritus faculty, and anyone the Faculty Profile System or a school directory lists as emeritus or former.
- Lecturers, adjunct and visiting faculty, and clinical-only posts, in the schools read from the Catalogue. These posts do not normally come with a research group a student could join. The rule is `NOT_RESEARCH_RE` in `catalogue.py`.
- Anyone without an email, or whose name fits two different people in the email source.

## Keeping within the rules

- Check robots.txt before adding a site, and respect any "Access Restricted" signal.
- Requests go one at a time, 1.5 seconds apart, and are cached. The roster changes slowly, so refresh it monthly at most.
- No person's name or address is sent to the sites.
