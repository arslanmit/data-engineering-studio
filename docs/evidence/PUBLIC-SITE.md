# Public portfolio deployment

| Field | Verified value |
| --- | --- |
| Site | [Ümit Arslan Data Engineering Studio](https://arslanmit.github.io/data-engineering-studio/) |
| First public deployment | [49653630372](https://github.com/arslanmit/data-engineering-studio/actions/runs/49653630372) |
| Updated Node 24 deployment | [49653920135](https://github.com/arslanmit/data-engineering-studio/actions/runs/49653920135) |
| Deployed commit | `95d75a9d1844751416f47221c9534b9a7bb3cb39` |
| Hosted CI including the static smoke test | [49653630318](https://github.com/arslanmit/data-engineering-studio/actions/runs/49653630318) |
| Verified | December 15, 2026, 21:38–21:40 UTC |

The public site contains a browser-only Purchase Replay mission and evidence links for all six local missions. It ships four allowlisted files. The build generates the browser fixture from the canonical local JSONL. The HTTP files matched the local build byte for byte after both deployments. HTTPS enforcement is enabled. All six mission evidence URLs returned HTTP 200.

Chromium loaded the public HTTPS site at 320, 390, 768, and 1366 CSS pixels. After load, each session went offline. All three deliveries returned a retry message and a selected total of $14.97. Keyboard selection and submission then returned two sales and $9.98. English and Turkish both showed the correct result without horizontal overflow. No browser runtime error occurred. The contexts requested only the four public files; gameplay triggered no network requests.

The first deployment completed with a Node 20 compatibility annotation. Updating the upload and deploy actions to pinned v5 releases removed the warning in the successful follow-up run. The static payload did not change.

| File | SHA-256 |
| --- | --- |
| index.html | `f6cc89ac6416f7237637a20ea2a3d46faca05726ee8cc91df54b286a35dadb08` |
| site.css | `4886cd2909fdf69f873a0a65625ec5ba0253519028c422c24df9b738b59b21f1` |
| site.js | `97ed22fb6176fb6dc2d1c0b2f8e376282b1b6a77a0fe33478e0dfab0bc1d7881` |
| fixture.js | `a0505d891ffcd93ed0b50e64c85f9669b8ca17c7ae4939ee76201363d0970796` |

The public build uses GitHub Free Pages, a standard Ubuntu runner, and a kilobyte-sized deployment artifact with one-day retention. No paid service or billing change was introduced. [Pages availability](https://docs.github.com/en/pages/getting-started-with-github-pages) · [Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage)

The other five missions run on the local studio. The public site has no visitor ingestion, live stream, or Python API. The offline test starts once the static assets have loaded.

## Mission Lab

On December 16, 2026, the static build added five missions with 22 selectable cases computed from the repository's synthetic fixtures. Chromium followed the Ultimate Incident link at the GitHub Pages project subpath, switched offline, and verified a successful KPI release and a blocked release. It also exercised Traffic Storm, Corrupted Packets, Frozen Pipeline, and successful and blocked Missing Revenue cases, including the JSON output at 320 px. Purchase Replay retained its bilingual and offline regression across four widths. The public site links to the setup guides for the local tools.

On December 16, 2026, both public Chromium tests passed after adding Turkish and English controls to the Mission Lab. The test switched to Turkish offline at 320 px, checked the translated outcome with the same case selected, then returned to Purchase Replay and verified the saved language.
