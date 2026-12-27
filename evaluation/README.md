# Test sets: which authority is responsible?

- `complaints.csv`: 19 complaints used while building the agents. Good for spotting breakage, not
  for a fair score.
- `new_complaints.csv`: 20 complaints written after the agents were finished. Use these scores.

## The first 19

19 complaints written for testing. They are **synthetic**, not from real citizens.

**How the labels were made:** Claude, an AI assistant that also helped write the agents, drafted
them from the sources in `your_notes`, before the agents were run on this set. The
project owner reviewed the list on 2026-12-23 and accepted 19. Complaint 1 (a ration card
delay) was removed before any run because it is not a civic issue. Describe the labels as
"AI-drafted, human-reviewed".

The two label columns:

- `expected_category`: ROADS, STREET_LIGHTING, SOLID_WASTE, WATER_SEWAGE, DRAINAGE, TREES,
  TRAFFIC, PUBLIC_SAFETY, OTHER
- `expected_authority`: GBA, BSWML, BWSSB, BESCOM, BTP, KSPCB, FOREST, IPGRS

If two answers are truly acceptable, separate them with `|`, for example `GBA|BSWML`. Check
official websites when unsure and put the link in `your_notes`.

Keep UTF-8 encoding when saving, or the Kannada and Hindi text will be damaged.

From `backend/`, after checking the labels:

```
uv run python -m civic_signal.evaluate ../evaluation/complaints.csv
```

It makes real Gemini calls, which cost a little. Results are saved in `evaluation/results/`.
Do not change the prompts to fit these 19 complaints; that would make the score meaningless.

## The 20 new complaints, run on 2026-12-26

**How they were made:** Claude, the AI assistant that also helped write the agents, wrote the
complaints and labels before any agent saw them. The agents were not changed afterwards. The project
owner reviewed the labels on 2026-12-26 and accepted all 20 without changes. That was after the
scores were known, so it was not a blind review. Three accept two authorities because responsibility is
shared or unclear.

**The comparison:** `single_agent.py` does the Intake and Authority Finder jobs in one agent, with
the same rules, model, page limit and contact check. Both systems ran every complaint three times,
alternating which went first. The Communication agent was not part of this test.

```
uv run python -m civic_signal.evaluate ../evaluation/new_complaints.csv --compare --rounds 3
```

This takes about 50 minutes because of Gemini's free limit of 15 calls a minute.

| Round | System | Category | Authority | Authority + checked contact | Contacts rejected | Median s | AI calls | Tokens |
|---|---|---|---|---|---|---|---|---|
| 1 | Two agents | 20 | 20 | 18 | 7 | 12.7 | 76 | 259,075 |
| 1 | One agent | 19 | 19 | 13 | 14 | 6.3 | 50 | 232,912 |
| 2 | Two agents | 19 | 19 | 18 | 8 | 8.4 | 81 | 277,607 |
| 2 | One agent | 18 | 19 | 13 | 11 | 4.8 | 48 | 207,309 |
| 3 | Two agents | 19 | 20 | 17 | 11 | 5.7 | 76 | 229,729 |
| 3 | One agent | 19 | 19 | 14 | 8 | 4.5 | 46 | 206,022 |

No run ended in an error.

**What it shows**
- Choosing the authority: almost no difference. The single agent missed one complaint, the bus one,
  all three times. The two agents missed one garbage complaint once.
- Usable contacts: the two agents did better, 53 of 60 against 40 of 60.
- Price: the two agents made 62% more AI calls, used 19% more tokens and were slower.

**Limits**
- 20 complaints run three times is still 20 complaints, not 60 separate ones.
- Two of them (21 and 40) are on topics that a fact in the prompt already covers.
- "Checked contact" means the contact is on an official page. Nobody called or wrote to test it.
- Official pages are kept in memory for an hour, so later rounds ran faster. Compare times only
  within a round.
- Text only: no photos, videos or voice notes.
- Complaint 35 (dogs chasing children) was marked an emergency in 5 of 6 runs. In the app the citizen
  would see the 112 notice first and would have to say it is not an emergency.

Do not change the agents to fit these complaints. After any change to the prompts, a fair score needs
a new set.
