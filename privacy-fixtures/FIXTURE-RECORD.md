# Privacy fixture record — 2026-12-17 19:55 UTC

Pack `2026-12-02.1` (frozen 2026-12-02). Result: **12/12 passed**.
Runner self-check: **7/7** deliberately bad outcomes flagged and the correct one passed.
Source under test (`cleaner.py`, `policy.py`, `delivery.py`, `pilot.py`) last changed in commit `eae895a` **and has uncommitted changes**.
Python 3.14.7, discord.py 2.7.1. Offline only: no bot, Discord connection or network request.

## Fingerprints (SHA-256)

- `cleaner.py` 313ff952680d27a3eaf5e04efc0f4ce7a9e3cab8613593a78e3c739b0a301205
- `rulesets.py` f038de18c2e26dc5cfbc769e26f2ad6de80d8173248782eeafaf520be1f8dc8d
- `rules/clearurls-data.min.json` 6778b151d3cc9f9e08a05b333f7268df835d0419d40ce7e6c3ad166ac507165d
- `rules/adguard-removeparam.txt` 9ba57088bf1e1f4afd56809ab11c001a88080ffbdeeff890e7954c4f9efc86a2
- `policy.py` a1bb8e676781fe533f67ff70845356d31d6f74f69e696e20342bcb74a454f58a
- `delivery.py` 333a766a91f6ae18a880185c7e2326fe0ab15d17d950e86fbce8d87e3d3a619e
- `pilot.py` cd33b7dcdb9b55abdaed0bbfb8c96482831473b48ba10857be466f0d78af72fe
- `privacy-fixtures/fixtures.json` 6d7153177b2abc4169476290953f6b8b33c4b44f73eef86dba725831a016c6f7
- `privacy-fixtures/versions/2026-11-30.1.json` 53a650c66c02d153279caa31e75e71a647387720177d3ab527e3cf60680fc4e2
- `privacy-fixtures/versions/2026-11-30.2.json` d4bf506049f13a985bbce8d93fcff897968b92ab410a6eb96f0f9b42f9356268
- `privacy-fixtures/run_fixtures.py` 685fc64ce75d44ffa14c45c5a6d79a74d1e2a8f33bf205d1041254fb94411ae1

## Cases

| Case | Public post | Result | Markers seen in private text |
|---|---|---|---|
| FX01-public — Ordinary tracked link, default visibility | Cleaned link: <https://example.org/fixture-public?id=1> | PASS | none |
| FX02-private-option — Same kind of link with private:true (pilot member only) | none | PASS | none |
| FX03-server-private-preview — Server policy requires private previews | none | PASS | none |
| FX04-nyt-gift — Official HTTPS NYT gift keeps its (shareable) gift code, drops smid | Cleaned link: <https://www.nytimes.com/fixture?unlocked_article_code=DEMO-GIFT-1130> | PASS | none |
| FX05-credential — Reset/login credential is never publishable | none | PASS | none |
| FX06-safelinks — Microsoft Safe Links wrapper left unchanged and private | none | PASS | none |
| FX07-wrapper — Unknown wrapper: extracted destination offered privately only | none | PASS | none |
| FX08-signed-unchanged — Possibly signed link is left alone, nothing posted | none | PASS | none |
| FX09-stays-stopped — Policy Off: command answers privately and posts nothing | none | PASS | none |
| FX10-unapproved-channel — Command used outside the approved channel | none | PASS | none |
| FX11-unenabled-server — Command from a server the operator never enabled | none | PASS | none |
| FX12-no-send-permission — Bot lacks Send Messages: fails closed with a private notice, no public fallback | none | PASS | none |

Markers in the last column appear only in the submitter's private response, which is expected for
private previews; they were checked absent from every public post and every captured log line.
This record does not cover what a second Discord member sees; that needs the live lab check.
