# Data responsibility

All survey data in this repository is synthetic. No real person or facility answered anything. The pipeline
still treats the data as if it were real, because the habits are the point.

The reference is the
[IASC Operational Guidance on Data Responsibility in Humanitarian Action](https://interagencystandingcommittee.org/operational-response/iasc-operational-guidance-data-responsibility-humanitarian-action).

| Practice | How this project does it |
| --- | --- |
| Consent | The first question. Without consent the form ends, and the record keeps no answers and never counts. |
| Collect only what is needed | One respondent name and phone number, for call-backs. No patient data. |
| Pseudonymise early | Names and phone numbers become keyed tokens (HMAC-SHA-256) while a record is loaded, before it is stored. Edits in the history get the same treatment. |
| Protect the key | The key is made on the first run, stays in the run folder and is never committed. Without it, tokens cannot be matched to people. |
| Locations | Exact GPS stays in the local warehouse, for the district check only. No public file of answers or results holds a facility location, and the map shows districts. The list of facilities used for sampling does hold coordinates; every facility in it is fictional (see below). |
| Small cells | Every public result (indicators and domain scores by district, type and group) is a sum over 5 facilities or more. The export stops with an error if a cell is smaller. The two field-work files, by enumerator and day, are the exception: they count 1 to 3 visits a row and hold no answers and no facility. |
| Deleted records | When a record is deleted on the server, its answers are removed from the warehouse as well: at the next run for ODK Central, and at the next full refresh for KoboToolbox, which does not report deletions (the runbook asks for one a day). |
| Access | One local account for the pipeline. In Power BI, one role for each region. |
| Keep and delete | A run lives in one folder. Deleting the folder deletes its data. |
| Secrets | `.env.example` lists the settings with no values. `.env`, credentials and keys are ignored by git. |

## What a real programme would still need

- A data protection impact assessment and an information sharing protocol, agreed before collection.
- Retention dates, a named data owner and a way for respondents to ask for removal.
- Encryption of the server's disk and backups, and accounts for each person with strong sign-in.
- The files by enumerator and day (`hfc_daily`, `enumerator_days`) kept private, because they rate single members of staff.
- A review of the sampling files. Here the facility list with coordinates is public because every facility in it
  is fictional. A real one should stay private.
- Advice on the national data protection law.
