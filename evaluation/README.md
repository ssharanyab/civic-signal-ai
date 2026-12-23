# Test set: which authority is responsible?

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
