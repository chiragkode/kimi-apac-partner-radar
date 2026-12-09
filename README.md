# Kimi APAC Partner Radar

An independent demo by Chirag Kode. It is not a Moonshot AI tool, it uses public sources only, and no company listed has been contacted.

## What it does, in one line

It finds the sovereign AI clouds, token factories and inference hosts in India and Southeast Asia that are choosing their model catalogues right now, and tells BD who to message, why now and what to say first.

## The idea

Kimi's weights are open, so the companies that resell open models are Moonshot's biggest channel in Asia. They fall into two groups:

- **Hosts that already resell Kimi.** Under the Kimi K3 License, a model-as-a-service business with more than $20M in revenue over any 12 months needs a separate agreement with Moonshot. That makes them licence and certified-partner conversations.
- **Hosts that sell DeepSeek, Qwen and GLM but not Kimi yet.** New business.

Both groups announce launches publicly. The radar watches for those launches and ranks the accounts.

## How it works

1. **Collect.** Scans Google News for token factories, model-as-a-service launches, sovereign AI clouds, neocloud build-outs and new Kimi listings.
2. **Read.** Pulls company, country and trigger from each headline, and drops companies already on the list.
3. **Score out of 100:**

| Part | Points | Rule |
|---|---|---|
| Trigger | 10–30 | Already resells Kimi 30, new MaaS without Kimi 28, rival lab partnership 24, GPU build-out 22, pivot to cloud 20 |
| Timing | 5–20 | Launch in the last 2 months 20, 2 to 5 months 15, 5 to 10 months 10 |
| Revenue | 12–25 | Above the $20M licence threshold 25, likely above 18, not confirmed 12 |
| Market | 6–15 | Singapore and India 15, Malaysia and Indonesia 13, rest of APAC 11, global hosts 6 |
| Contact | 3–10 | Named decision maker 10, role only 3 |

Tier A is 85+, tier B 72–84. Leads found automatically can't reach tier A until a person checks the proof link.

4. **Route.** Each lead comes with who to message, why now, a first line and a source link. The CSV imports into a CRM.

## Current read (9 Dec 2026)

- 11 hand-checked accounts: 5 tier A, 5 tier B, 1 tier C
- Top accounts: Singtel RE:AI, E2E Networks Blaze, Sarvam Token Factory, YTL AI Labs, Zankore by Indosat

The page also includes a 12-month plan for Kimi in India and Southeast Asia.

## Run it

```bash
python kimi_partner_radar.py              # live news scan + seed leads
python kimi_partner_radar.py --no-live    # score the seed leads only
```

Python 3.9+, standard library only, runs in Google Colab.

## Limits

- I can't see which hosts have already signed agreements with Moonshot, so the licence lane is a checklist, not an accusation.
- Revenue bands use public figures only.
- Some dates aren't confirmed and are marked.
