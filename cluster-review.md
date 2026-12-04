# Cluster review: 382 clusters with 2+ members

Source: `http://127.0.0.1:8777/api/data` (3,573 claims, 3,086 clusters, 382 multi-member).

## Summary

| Verdict | Clusters |
|---|---|
| Identical text (same normalized sentence from different files). Correct. | 211 |
| Same sentence, extracted in different lengths (fragment and full sentence) or with OCR/hyphenation differences. Correct. | ~120 |
| Different wording, same claim. Correct. | ~35 |
| **Should be split** (mixes different claims) | **4** |
| **Should be merged** with another cluster (same claim, split across clusters) | **12 groups (27 clusters)** |
| Weak or noisy (not real claims, or a fragment with no meaning alone) | 6 |

Overall, the clusters are reliable. Almost all the problems are in the largest clusters (built through semantic links) or come from the same claim being spread across several small clusters.

---

## 1. Clusters to split

### C00001 (22 members): Gandhi assassination
This cluster mixes at least three separate claims. They were linked because they all mention "Gandhi" and "1948":
- **A. "Godse was an RSS member / RSS activist."** This is the contested claim. Members: "Gandhi's murderer was an RSS activist", "Godse who was still part of RSS when he killed…", "assassination of Mahatma Gandhi by one of the RSS members", "Godse… had been a member of the RSS", "a long-term RSS supporter".
- **B. "Patel / the government banned the RSS after the assassination."** This is a historical fact, not a contested claim. Members: "After the assassination of Gandhiji in February 1948, Sardar Patel banned the RSS" (x2), "Sardar Patel ji banned the RSS…", "Sardar Patel had banned the RSS in February 1948…", "The government overlooked its order when the RSS was banned…".
- **C. Extra charges that need their own tag:**
  - "the RSS leadership was the co-accused in the conspiracy to murder Gandhi"
  - "[RSS] was responsible for violence during the Partition"
  - "the assassination… was justified by Godse… under the pretext of protecting Hinduism"

Many members say both A and B ("banned after a former member Godse assassinated Gandhi"). Put those in A, because the membership claim is the one being rebutted.

### C00002 (10 members): generic labels for the RSS
This cluster mixes three different claims:
- **India belongs only to Hindus:** "promotes Hindutva… believes India only belongs to Hindus", "BJP and other Hindu nationalist parties believe that India belongs only to Hindus", "consider Hindus to be the only true Indians".
- **Anti-Muslim / anti-minority organisation:** "anti-Muslim organization aiming at the supremacy of Hindus", "trenchantly an anti-minority organisation", "Anti-Muslim organisation named RSS".
- **Extremist / militant label:** "an extreme Hindu-nationalist organization", "Hindu militant organization and progenitor of Hindutva/Hindu supremacist ideology", "an extremist nationalist organisation", "the Hindu chauvinist RSS".

### C00006 (5 members): "Muslims are its main targets"
"virtually military raising of the flag" is a separate claim about militaristic ritual. It only joined because it comes from the same long sentence. Move it out.

### C00103 (2 members): bibliography entries
"Affiliations of Faith (Part I): HAF and the Global Sangh" and "Affiliations of Faith: Joined at the Hip" are two different reports, and neither is a claim. Mark both as excluded.

---

## 2. Clusters to merge (same claim, currently split)

| Merge | Shared claim |
|---|---|
| **C00030 + C00110 + C00317** | RSS did not hoist the Tricolour (at its Nagpur HQ) for 52 years |
| **C00026 + C00225** | RSS men distributed sweets / celebrated after Gandhi's death |
| **C00041 + C00188** | RSS's communal "poison" / "fanatical creed" led to Gandhi's death |
| **C00032 → C00001 (part A)** | Godse was an RSS member / close to Savarkar |
| **C00005 + C00009** | Hindu(tva) vigilantes impose brutal "cultural policing" on minorities |
| **C00010 + C00033** | A parallel / de facto Hindu Rashtra is forming through para-state structures |
| **C00023 + C00312** (C00042 related) | RSS never accepted / rejected the Constitution |
| **C00035 + C00112 + C00127** | RSS is a "fascist and fundamentalist" organisation that has captured all institutions. Two of the C00035 and C00127 lines look like the same quote. |
| **C00122 + C00300** | RSS was founded on / inspired by fascism (Mussolini) and Nazism |
| **C00141 + C00143** | Hindutva = Hindu supremacy / Hindus must have primacy |
| **C00248 + C00336** | RSS did not take part in / contribute to the freedom movement |
| **C00002 (anti-Muslim part) + C00086** | Being anti-Muslim is the core of RSS ideology |

### Related but not the same claim (a shared tag works better than a merge)
- **Compared to Islamist groups:** C00072 (Taliban), C00104 (ISIS), C00269 (Muslim Brotherhood).
- **Nazi analogy:** C00004 (Nazification), C00058 (Nuremberg laws), C00084 (inspired by Nazi treatment of Jews), C00202 (Golwalkar admired Nazis), C00277 (history is to Hindutva what race science was to Nazism).
- **Collaborated with the British:** C00008 (helped the British) and C00137 (Savarkar's stipend).
- **Parallel / deep state:** C00047, C00099, C00168, C00281.
- **Non-Hindus excluded from the nation:** C00263, C00297, C00044.

---

## 3. Weak or noisy clusters (correct grouping, low value)
- **C00031**: two book-title citations ("Pogrom in Gujarat…") and the fragment "…the violence of Hindu nationalism". These are not claims.
- **C00040**: "Out-group [is characterized as] Rapist / Conspirator / Threat". These are three different table rows. The grouping works as a tag, but they are three statements.
- **C00036**: links "inspired by German nationalism and Nazism" with "violence is one of the privileged means". The two only join through the full sentence. Fine if you group by source passage; split if you want one claim per cluster.
- **C00305, C00359, C00372**: the fragment members ("The pogrom in Gujarat further amplified the phenomenon", "They were here doing the same vis-à-vis the judiciary", "much like Islamic fundamentalists and fascists") have no meaning alone. The full-sentence members carry the claim.

---

## 4. Everything else: correct
The other clusters fall into these groups:
- **Identical sentences** quoted across files (211 clusters).
- **Fragment and full sentence** (C00007, C00014, C00015, C00020, C00021, C00024, C00028, C00047, C00049, C00055, C00060… C00369, C00371): the same sentence from the same source, cut at different lengths or with line-break hyphens ("Sangh Pari-var", "ma-joritarian").
- **Paraphrase, same claim**: C00003, C00027, C00029, C00034, C00039, C00043, C00044, C00045, C00046, C00053, C00072, C00075, C00086, C00088, C00097, C00104, C00137, C00140, C00150, C00159, C00169, C00172, C00174, C00194, C00202, C00221, C00235, C00236, C00249, C00263, C00269, C00273, C00277, C00289, C00297, C00308, C00350, C00355, C00364.
