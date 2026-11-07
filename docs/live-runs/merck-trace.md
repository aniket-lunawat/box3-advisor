# Execution trace: Merck

Started 2026-11-07T03:18:59 UTC. Conversation ac413b7219bf4312a4159d427fa3c789.


## User: Investigate "Merck". Find the business and technology opportunities that would create the most value, and how to implement them. Produce the intelligence report.

> **Agent:** I'll check for earlier investigations and run a first research pass to settle which "Merck" is meant, since the name is ambiguous.
1. **recall_investigations** `` -> ok: No earlier investigations of that name. — why: I'll check for earlier investigations and run a first research pass to settle which "Merck" is meant, since the name is ambiguous.
    - research · search_web: `Merck & Co. full year 2024 revenue results Keytruda` -> ok: 8 results, 8 new
    - research · search_web: `Merck KGaA Darmstadt full year 2024 sales EBITDA pre results` -> ok: 7 results, 6 new
    - research · search_web: `Merck & Co. 2025 full year revenue results Keytruda Gardasil` -> ok: 8 results, 7 new
    - research · search_web: `Merck KGaA 2025 annual results sales Electronics Life Science Healthcare` -> ok: 7 results, 6 new
    - research · read_document: `https://www.merck.com/news/merck-co-inc-rahway-n-j-usa-announces-fourth-quarter-and-full-year-2025-…` -> FAILED: Failed: That URL wasn't in your search results, so it can't be opened.
    - research · read_document: `https://www.merckgroup.com/en/news/q4-2025-05-03-2026.html` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://www.merckgroup.com/en/news/q4-2025-05-03-2026.html
    - research · read_document: `https://www.reuters.com/legal/litigation/merck-tops-third-quarter-estimates-keytruda-gardasil-outpe…` -> FAILED: Failed: 401 Client Error: HTTP Forbidden for url: https://www.reuters.com/legal/litigation/merck-tops-third-quarter-est…
    - research · read_document: `https://www.merck.com/news/merck-highlights-progress-advancing-broad-diverse-pipeline/` -> ok: Read 8,000 characters
    - research · read_document: `https://www.emdgroup.com/en/news/q4-2025-05-03-2026.html` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://www.emdgroup.com/en/news/q4-2025-05-03-2026.html
    - research · read_document: `https://flcube.com/merck-keytruda-revenue-drives-65-5b-sales-despite-gardasil-china-slump/` -> ok: Read 4,683 characters
    - research · search_web: `Merck KGaA 2025 net sales billion euros EBITDA pre 2026 outlook` -> ok: 8 results, 5 new
    - research · search_web: `Merck KGaA Electronics Life Science Healthcare strategy 2026 challenges Belzutifan Bavencio` -> ok: 8 results, 8 new
    - research · search_web: `Merck & Co Keytruda loss of exclusivity 2028 strategy Verona Cidara` -> FAILED: Skipped: tool limit reached
   - research returned 40 new evidence items
2. **research** `What are the companies called Merck, what does each do, and which is the larger/most commonly meant…` -> ok: Research summary (the sub-agent's own, unverified): ANSWER: Two major companies are commonly called "Merck". The one most people mean by "Merck" in pharma news… — why: I'll check for earlier investigations and run a first research pass to settle which "Merck" is meant, since the name is ambiguous.
   - entity identified: Merck & Co., Inc. (MSD outside US/Canada) (company, medium); alternatives: Merck KGaA, Darmstadt, Germany (science & technology group, ~€21B sales)
3. **identify_entity** `` -> ok: Identified as Merck & Co., Inc. (MSD outside US/Canada) (company). Alternatives noted: Merck KGaA, Darmstadt, Germany (science & technology group, ~€21B sales).
- **PLAN:** [done] Identify entity (Merck & Co. chosen; KGaA alternative) | [doing] Research AI/digital in R&D, clinical trials, manufacturing, commercial | [todo] Research competitors and Keytruda LOE / subcutaneous strategy | [todo] Check existing adoption of key technologies | [todo] Technology maturity (research_trend) | [todo] Score opportunities, decide, finance if justified | [todo] Write report
4. **search_library** `Three-Box Solution` -> ok: [L1] The Three-Box Solution, What to change: typical actions by box (built-in summary)
> **Agent:** Next I'll research Merck's technology and AI investments, plus its manufacturing and competitive position.
    - research · search_web: `Merck MSD AI drug discovery partnership 2025` -> ok: 8 results, 8 new
    - research · search_web: `Merck digital twin manufacturing AI generative AI` -> ok: 8 results, 8 new
    - research · search_sec_filings: `Merck artificial intelligence` -> ok: No results
    - research · read_document: `https://www.merck.com/news/merck-expands-innovative-internal-generative-ai-solutions-helping-to-del…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/news/merck-and-google-cloud-partner-to-accelerate-agentic-ai-enterprise-trans…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/news/merck-and-mayo-clinic-announce-new-research-and-development-collaboratio…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/stories/5-ways-were-transforming-artificial-intelligence-into-impact/` -> ok: Read 7,604 characters
    - research · read_document: `https://www.pharmafocusamerica.com/technotrends/merck-partners-with-ai-company-to-accelerate-drug-d…` -> ok: Read 2,685 characters
    - research · search_web: `Merck & Co. Variational AI Enki collaboration announcement` -> ok: 7 results, 7 new
    - research · search_web: `MSD Merck AI manufacturing predictive analytics plant Rahway Wilson` -> ok: 8 results, 8 new
    - research · read_document: `https://www.merck.com/bdl_item/variational-ai-enters-collaboration-with-merck-to-apply-generative-a…` -> ok: Read 3,218 characters
    - research · search_web: `Merck MSD NVIDIA AI collaboration manufacturing digital twin` -> ok: 8 results, 5 new
    - research · search_web: `Merck GPTeal internal AI platform employees large language model` -> FAILED: Skipped: tool limit reached
    - research · search_web: `Merck clinical trials AI site selection patient matching MSD 2025 2026` -> FAILED: Skipped: tool limit reached
   - research returned 36 new evidence items
5. **research** `What AI, machine learning, generative AI, digital twin, and data platform initiatives has Merck & C…` -> ok: Research summary (the sub-agent's own, unverified): Scope note: many search hits for "Merck" are Merck KGaA (Darmstadt, a different company: Siemens MoU Sep 20… — why: Next I'll research Merck's technology and AI investments, plus its manufacturing and competitive position.
    - research · search_web: `Merck cost savings program 2025 Keytruda patent cliff restructuring` -> ok: 8 results, 8 new
    - research · search_web: `Keytruda Qlex subcutaneous uptake sales` -> ok: 7 results, 7 new
    - research · search_sec_filings: `Keytruda Qlex` -> ok: 5 results, 5 new
    - research · read_document: `https://www.merck.com/news/merck-co-inc-rahway-n-j-usa-announces-third-quarter-2026-financial-resul…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.biospace.com/business/merck-looks-ahead-to-another-year-of-investment-as-keytruda-cliff…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.fiercepharma.com/pharma/merck-joins-big-pharma-cost-cutting-crowd-revealing-plan-save-3…` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://www.fiercepharma.com/pharma/merck-joins-big-pharma-cost-cutting-cr…
    - research · read_document: `https://en.edaily.co.kr/news/eda202610135058/` -> ok: Read 8,000 characters
    - research · read_document: `https://intuitionlabs.ai/articles/merck-2026-restructuring-patent-cliff-ai` -> ok: Read 8,000 characters
    - research · search_web: `Merck restructuring charge 2026 workforce reduction Keytruda LOE 2028 biosimilar` -> ok: 8 results, 7 new
    - research · search_web: `Bristol Myers Squibb Opdivo Qvantig subcutaneous sales 2026 cost reduction` -> ok: 8 results, 8 new
    - research · search_web: `Pfizer cost realignment 2026 patent cliff Keytruda-like subcutaneous` -> ok: 8 results, 7 new
    - research · search_web: `AbbVie 2026 business development acquisition Skyrizi Rinvoq patent cliff Humira` -> ok: 8 results, 8 new
    - research · read_document: `https://www.fool.com/earnings/call-transcripts/2026/10/29/bristol-myers-squibb-bmy-q3-2026-earnings…` -> FAILED: Skipped: tool limit reached
    - research · read_document: `https://www.fiercepharma.com/pharma/pfizer-unveils-additional-25b-planned-cost-savings-through-2029` -> FAILED: Skipped: tool limit reached
    - research · read_document: `https://www.fool.com/investing/2026/06/30/this-pharmaceutical-giant-just-poured-11-billion-o/` -> FAILED: Skipped: tool limit reached
   - research returned 49 new evidence items
6. **research** `How are large pharma companies (Merck, BMS, Pfizer, AbbVie) responding to patent cliffs via subcuta…` -> ok: Research summary (the sub-agent's own, unverified): Research on how large pharma responds to patent cliffs (subcutaneous reformulation, BD, cost cuts), with fo… — why: Next I'll research Merck's technology and AI investments, plus its manufacturing and competitive position.
7. **research_trend** `AI in clinical trial operations and drug discovery` -> ok: [O1] Papers per year matching all the words, as the exact phrase found too few: 2017: 386; 2018: 470; 2019: 644; 2020: 941; 2021: 1,181; 2022: 1,582; 2023: 2,3… — why: Next I'll research Merck's technology and AI investments, plus its manufacturing and competitive position.
> **Agent:** I'll record what I've found, then check adoption for the main technologies.
   - F1 [identity, interpretation] 'Merck' is ambiguous: Merck & Co. (US, ~$65B FY2025 sales, MSD outside US/Canada) vs Merck KGaA (Germany, ~€21B). Merck & Co. chosen as the most likely meaning… (W3, W8, W9)
   - F2 [financial, verified_fact] FY2025 worldwide sales were $65.0B; Keytruda/Keytruda Qlex $31.7B (about half of sales); Gardasil $5.2B (-39%, China collapse); Winrevair $1.4B; Animal Health … (W3, W8, W6)
   - F3 [challenge, verified_fact] The FY2025 10-K says Keytruda sales will be materially negatively affected by biosimilar competition around 2028-2029. Analysts put Keytruda at roughly 46-56% … (W82, W85, W91)
   - F4 [operations, verified_fact] Merck announced about $3B of annual cost savings by end-2027, including ~6,000 job cuts (~8% of staff) and a manufacturing-network and real-estate restructurin… (W77, W78, W79, W81, W83)
   - F5 [business, verified_fact] Keytruda Qlex (subcutaneous, Alteogen technology) was approved in Sept 2025. Q3 2026 sales were $830M, and UBS estimates ~16% conversion in Sept 2026, ahead of… (W86, W87, W88)
   - F6 [technology_adoption, verified_fact] Merck states it already uses AI broadly: an in-house LLM platform for clinical study reports (first draft cut from 2-3 weeks to 3-4 days, human-review hours cu… (W42, W52)
   - F7 [technology_adoption, verified_fact] Partnership announced Apr 2026 with Google Cloud: up to $1B, multi-year, agentic AI (Gemini Enterprise) across R&D, manufacturing, commercial and corporate fun… (W51)
   - F8 [technology_adoption, verified_fact] Mayo Clinic collaboration (Feb 2026) for AI-enabled virtual cell and target identification (IBD, atopic dermatitis, MS), and Variational AI generative small-mo… (W41, W48, W47)
   - F9 [technology_adoption, unknown] No evidence found of Merck & Co. digital-twin deployments; digital-twin results found belong to Merck KGaA. Manufacturing AI claims for Merck & Co. are only ge… (W49, W50, W53)
   - F10 [market_signal, verified_fact] Research output on AI in clinical trials and drug discovery grew from 386 papers (2017) to 5,121 (2025): the technology is in the steep middle of its S-curve. (O1)
   - F11 [competitors, interpretation] Peers face similar cliffs. BMS Opdivo Qvantig reached ~17% conversion; Pfizer extended its cost program to ~$6.7B total; AbbVie offset Humira with Skyrizi/Rinv… (W86, W88)
   - F12 [financial, verified_fact] The CFO said 2027 is 'another year of investment' and business development remains a priority. 2026 guidance includes a ~$3.65/share one-time charge for the Ci… (W89, W91)
8. **record_findings** `` -> ok: Recorded 12 findings: F1, F2, F3, F4, F5, F6, F7, F8, F9, F10, F11, F12. — why: I'll record what I've found, then check adoption for the main technologies.
   - gap G1 (accept_limitation): No quantified results of AI programs beyond clinical study reports (no independent verification).
   - gap G2 (research): Merck & Co. manufacturing/supply chain AI and digital twin status
   - gap G3 (accept_limitation): Keytruda Qlex vs IV net pricing and the biosimilar entry timeline
   - gap G4 (research): Animal Health growth options and Gardasil/China recovery
9. **note_gaps** `` -> ok: Gaps noted: G1, G2, G3, G4. Closed: none. — why: I'll record what I've found, then check adoption for the main technologies.
    - research · search_web: `Merck generative AI clinical development regulatory documentation` -> ok: 8 results, 8 new
    - research · search_web: `Merck MSD agentic AI clinical trials 2025` -> ok: 7 results, 6 new
    - research · search_sec_filings: `Merck generative AI` -> ok: No results
    - research · read_document: `https://www.merck.com/news/merck-expands-innovative-internal-generative-ai-solutions-helping-to-del…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/news/merck-and-google-cloud-partner-to-accelerate-agentic-ai-enterprise-trans…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.mckinsey.com/about-us/new-at-mckinsey-blog/with-gen-ai-merck-and-mckinsey-transform-cli…` -> FAILED: Failed: HTTPSConnectionPool(host='www.mckinsey.com', port=443): Read timed out. (read timeout=20)
    - research · search_web: `Merck McKinsey clinical study report gen AI platform` -> ok: 8 results, 3 new
    - research · search_web: `Merck AI regulatory submission document drafting FDA 2026` -> ok: 8 results, 7 new
    - research · search_sec_filings: `Merck artificial intelligence clinical` -> ok: 3 results, 3 new
    - research · read_document: `https://www.mckinsey.com/industries/life-sciences/our-insights/rewiring-pharmas-regulatory-submissi…` -> FAILED: Failed: HTTPSConnectionPool(host='www.mckinsey.com', port=443): Read timed out. (read timeout=20)
    - research · read_document: `https://www.merck.com/stories/5-ways-were-transforming-artificial-intelligence-into-impact/` -> ok: Read 7,604 characters
    - research · search_web: `Merck jobs generative AI medical writing clinical data science` -> ok: 8 results, 5 new
   - research returned 28 new evidence items
10. **check_existing_adoption** `` -> ok: Research summary (the sub-agent's own, unverified): Answer: Yes. Merck (MSD outside US/Canada) has publicly disclosed in-production or scaling use of generativ… — why: I'll record what I've found, then check adoption for the main technologies.
    - research · search_web: `Merck digital twin manufacturing AI` -> FAILED: Failed: No results found.
    - research · search_web: `Merck & Co. AI manufacturing optimization pharmaceutical plants` -> ok: 7 results, 7 new
    - research · search_sec_filings: `Merck digital twin` -> ok: No results
    - research · search_web: `Merck MSD manufacturing AI digital twin Rahway continuous manufacturing` -> ok: 8 results, 7 new
    - research · read_document: `https://www.merck.com/stories/5-ways-were-transforming-artificial-intelligence-into-impact/` -> ok: Read 7,604 characters
    - research · search_web: `Merck & Co. manufacturing machine learning process optimization biologics` -> ok: 8 results, 7 new
    - research · read_document: `https://www.merck.com/news/merck-expands-innovative-internal-generative-ai-solutions-helping-to-del…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.themedicinemaker.com/issues/2026/articles/march/machine-learning-enables-realtime-biopr…` -> ok: Read 4,773 characters
    - research · read_document: `https://jobs.merck.com/us/en/job/R420015/Senior-Specialist-Manufacturing-Data-Engineering-Digital-I…` -> ok: Read 1,910 characters
    - research · read_document: `https://pubsonline.informs.org/doi/10.1287/msom.2024.0860` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://pubsonline.informs.org/doi/10.1287/msom.2024.0860
    - research · search_web: `Merck Rahway continuous manufacturing digital twin AI` -> ok: 8 results, 5 new
    - research · search_web: `Merck & Co. Rahway AI manufacturing partnership 2025` -> ok: 7 results, 6 new
    - research · read_document: `https://aiche.onlinelibrary.wiley.com/doi/abs/10.1002/btpr.70058` -> FAILED: Skipped: tool limit reached
    - research · read_document: `https://www.merck.com/news/merck-and-google-cloud-partner-to-accelerate-agentic-ai-enterprise-trans…` -> FAILED: Skipped: tool limit reached
    - research · read_document: `https://www.merck.com/research/areas-of-innovation/data-science-and-artificial-intelligence/` -> FAILED: Skipped: tool limit reached
   - research returned 22 new evidence items
11. **check_existing_adoption** `` -> ok: Research summary (the sub-agent's own, unverified): Research question: does Merck & Co., Inc., Rahway, NJ (MSD outside US/Canada) already use, build, pilot or … — why: I'll record what I've found, then check adoption for the main technologies.
    - research · search_web: `Merck Animal Health artificial intelligence data analytics` -> FAILED: Failed: No results found.
    - research · search_web: `MSD Animal Health AI precision livestock connected device` -> FAILED: Failed: No results found.
    - research · search_sec_filings: `Merck Animal Health digital` -> ok: 5 results, 5 new
    - research · search_web: `Merck Animal Health AI` -> ok: 8 results, 8 new
    - research · search_web: `MSD Animal Health digital farming data` -> ok: 7 results, 7 new
    - research · search_web: `Merck Animal Health Sensing Care precision livestock` -> ok: 8 results, 8 new
    - research · read_document: `https://investor.salesforce.com/news/news-details/2026/Merck-Animal-Health-Selects-Salesforces-Agen…` -> ok: Read 183 characters
    - research · read_document: `https://www.merck-animal-health.com/research-and-innovation/technology-labs/` -> ok: Read 5,446 characters
    - research · read_document: `https://www.merck-animal-health.com/research-and-innovation/business-development/` -> ok: Read 7,105 characters
    - research · read_document: `https://www.merck.com/news/merck-animal-health-completes-minority-investment-in-leeo-precision-farm…` -> ok: Read 8,000 characters
    - research · read_document: `https://finance.yahoo.com/markets/stocks/articles/salesforce-ai-win-merck-highlights-043212701.html` -> ok: Read 7,896 characters
    - research · search_web: `Merck Animal Health acquires Vence virtual fencing` -> ok: 8 results, 8 new
    - research · search_web: `Merck Animal Health machine learning job veterinary data scientist` -> FAILED: Skipped: tool limit reached
    - research · search_web: `Merck Animal Health SenseHub AI algorithm` -> FAILED: Skipped: tool limit reached
   - research returned 36 new evidence items
12. **check_existing_adoption** `` -> ok: Research summary (the sub-agent's own, unverified): Answer: Yes, on the evidence found, Merck's animal health business (Merck Animal Health in US/Canada, MSD A… — why: I'll record what I've found, then check adoption for the main technologies.
> **Agent:** Merck already uses AI in all three areas, so I'll look at extending those uses rather than starting new ones. Next I'll check commercial AI and the pricing and market-access pressure.
    - research · search_web: `Merck MSD AI commercial launch HCP engagement next-best-action agentic` -> ok: 8 results, 8 new
    - research · search_web: `Merck Sharp & Dohme generative AI sales force market access` -> FAILED: Failed: No results found.
    - research · search_sec_filings: `Merck artificial intelligence commercial` -> ok: No results
    - research · read_document: `https://www.merck.com/news/merck-and-google-cloud-partner-to-accelerate-agentic-ai-enterprise-trans…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.fiercepharma.com/marketing/mercks-new-ai-commercial-strategy-reimagining-engagement-hcps` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://www.fiercepharma.com/marketing/mercks-new-ai-commercial-strategy-r…
    - research · search_web: `Merck AI sales representatives next best action HCP personalization` -> ok: 8 results, 7 new
    - research · read_document: `https://www.mmm-online.com/news/merck-holograms-pharma-marketing-final-frontier/` -> FAILED: Failed: That page redirected too many times.
    - research · search_web: `Merck holograms HCP avatars AI marketing` -> ok: 8 results, 7 new
    - research · search_web: `Merck market access AI pilot payer` -> ok: 7 results, 6 new
    - research · read_document: `https://www.indegene.com/what-we-think/blogs/merck-genai-scale-up` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/stories/5-ways-were-transforming-artificial-intelligence-into-impact/` -> ok: Read 7,604 characters
    - research · read_document: `https://www.beri.net/article/merck-google-cloud-1b-agentic-ai-pharma-deal` -> ok: Read 8,000 characters
    - research · search_web: `Merck field representatives generative AI chatbot HCP insights` -> FAILED: Skipped: tool limit reached
    - research · search_web: `Merck commercial AI launch Winrevair Enflonsia Keytruda digital HCP engagement AI` -> FAILED: Skipped: tool limit reached
    - research · search_web: `Merck job posting AI commercial analytics next best action` -> FAILED: Skipped: tool limit reached
   - research returned 24 new evidence items
13. **check_existing_adoption** `` -> ok: Research summary (the sub-agent's own, unverified): Answer: Yes, Merck (MSD) uses and is investing in AI that touches commercial/HCP engagement, with the stron… — why: Merck already uses AI in all three areas, so I'll look at extending those uses rather than starting new ones. Next I'll check commercial AI and the pricing and market-access pressure.
    - research · search_web: `Merck most-favored-nation agreement Trump drug pricing 2025` -> FAILED: Failed: No results found.
    - research · search_web: `TrumpRx direct-to-consumer drug prices pharma companies` -> ok: 8 results, 8 new
    - research · search_sec_filings: `Inflation Reduction Act negotiation Keytruda` -> ok: 1 results, 1 new
    - research · search_web: `Merck TrumpRx agreement Keytruda pricing` -> ok: 8 results, 8 new
    - research · search_web: `Merck direct-to-patient platform launch 2026` -> ok: 8 results, 8 new
    - research · search_web: `Merck Keytruda Medicare negotiation selected drug 2028 price` -> ok: 8 results, 8 new
    - research · read_document: `https://www.merck.com/news/merck-reaches-agreement-with-u-s-government-to-expand-access-to-medicine…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/stories/our-q2-2026-financial-results/` -> ok: Read 3,995 characters
    - research · read_document: `https://www.npr.org/2026/07/16/nx-s1-5894947/trump-rx-medicine-drugs-health-care-pfizer-low-prices-…` -> ok: Read 8,000 characters
    - research · search_web: `Keytruda excluded Medicare negotiation 2028 list CMS January 2026 Merck` -> ok: 8 results, 5 new
    - research · read_document: `https://www.biopharmadive.com/news/medicare-drug-price-negotiation-IV-subcutaneous-opdivo-keytruda/…` -> FAILED: Failed: 403 Client Error: Forbidden for url: https://www.biopharmadive.com/news/medicare-drug-price-negotiation-IV-subc…
    - research · search_web: `Merck 2026 guidance pricing pressure MFN Medicaid impact Januvia direct-to-patient` -> ok: 8 results, 7 new
    - research · read_document: `https://www.kff.org/medicare/key-facts-about-medicare-drug-price-negotiation/` -> FAILED: Skipped: tool limit reached
    - research · read_document: `https://www.healthaffairs.org/content/forefront/trump-administration-s-deals-pharma-policy-progress…` -> FAILED: Skipped: tool limit reached
    - research · search_web: `drugmakers direct-to-patient cash sales Lilly Pfizer AstraZeneca BMS digital platform 2026` -> FAILED: Skipped: tool limit reached
   - research returned 44 new evidence items
14. **research** `How do US drug pricing policies (Medicare negotiation under IRA, most-favored-nation agreements, Tr…` -> ok: Research summary (the sub-agent's own, unverified): Research stopped early: the tool-call limit was reached before I could open the KFF and Health Affairs page… — why: Merck already uses AI in all three areas, so I'll look at extending those uses rather than starting new ones. Next I'll check commercial AI and the pricing and market-access pressure.
> **Agent:** I have enough evidence. Merck already has AI in every area I checked, so I'll score opportunities that extend or integrate existing work, and I'll reject the weaker ones.
   - OPP1 Extend the gen-AI clinical study report platform into an end-to-end regulatory submission and label factory: importance 5 x capability 4 x feasibility 4 = 80/125; adoption not_checked
   - OPP2 Agentic clinical trial operations: site selection, enrolment forecasting and dropout prevention across the Phase 3 portfolio: importance 4 x capability 4 x feasibility 3 = 48/125; adoption not_checked
   - OPP3 AI-enabled biologics manufacturing: scale vision inspection and process digital twins for SC Keytruda and vaccines, linked to the network restructuring: importance 4 x capability 3 x feasibility 3 = 36/125; adoption not_checked
   - OPP4 Agentic launch orchestration for HCP engagement and market access during the ~20-launch period: importance 4 x capability 3 x feasibility 3 = 36/125; adoption not_checked
   - OPP5 Animal Health: turn the connected sensor and tag data estate into subscription and data services: importance 3 x capability 3 x feasibility 3 = 27/125; adoption not_checked
   - OPP6 Merck-owned digital direct-to-patient platform to extend TrumpRx cash-price offers: importance 2 x capability 3 x feasibility 3 = 18/125; adoption not_checked
   - OPP7 Additional standalone AI discovery partnerships (more generative-chemistry or virtual-cell deals): importance 3 x capability 3 x feasibility 2 = 18/125; adoption not_checked
15. **record_opportunities** `` -> ok: Recorded: OPP1 Extend the gen-AI clinical study report platform into an end-to-end regulatory submission and label factory quality 80/125; OPP2 Agentic clinica… — why: I have enough evidence. Merck already has AI in every area I checked, so I'll score opportunities that extend or integrate existing work, and I'll reject the weaker ones.
    - research · search_web: `Merck MSD AI clinical trial site selection patient matching` -> ok: 8 results, 8 new
    - research · search_web: `Merck artificial intelligence clinical trials 2025` -> ok: 8 results, 6 new
    - research · search_sec_filings: `Merck artificial intelligence clinical trials` -> ok: 3 results, 3 new
    - research · read_document: `https://www.merck.com/stories/5-ways-were-transforming-artificial-intelligence-into-impact/` -> ok: Read 7,604 characters
    - research · read_document: `https://www.msd.com/news/msd-expands-innovative-internal-generative-ai-solutions-helping-to-deliver…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.dpharmconference.com/event/dpharm-2026/session/merck-impact-applying-ai-site-identifica…` -> ok: Read 1,286 characters
    - research · read_document: `https://www.clinicaltrialvanguard.com/conference-coverage/merck-outlines-strategic-shift-toward-cli…` -> ok: Read 8,000 characters
    - research · read_document: `https://www.merck.com/research/areas-of-innovation/data-science-and-artificial-intelligence/` -> ok: Read 5,379 characters
    - research · search_web: `Merck clinical trial AI partnership patient recruitment retention vendor` -> ok: 8 results, 6 new
    - research · search_web: `Merck Rahway job posting clinical trial AI machine learning site selection` -> ok: 8 results, 8 new
    - research · read_document: `https://www.ceotodaymagazine.com/2026/05/merck-rebuilding-clinical-research-ai/` -> ok: Read 8,000 characters
    - research · read_document: `https://www.googlecloudpresscorner.com/2026-04-22-Merck-and-Google-Cloud-Partner-to-Accelerate-Agen…` -> ok: Read 4,483 characters
    - research · search_web: `Merck KGaA OR MSD dropout prediction retention clinical trial machine learning` -> FAILED: Skipped: tool limit reached
   - research returned 21 new evidence items
16. **check_existing_adoption** `` -> ok: Research summary (the sub-agent's own, unverified): Question: does Merck & Co. (MSD outside US/Canada) already use, build, pilot or invest in AI for clinical t…
   - OPP8 Extend the gen-AI clinical study report platform into an end-to-end regulatory submission and label factory: importance 5 x capability 4 x feasibility 4 = 80/125; adoption partial
   - OPP9 AI-enabled biologics manufacturing: scale vision inspection and process digital twins for SC Keytruda and vaccines, linked to the network restructuring: importance 4 x capability 3 x feasibility 3 = 36/125; adoption partial
   - OPP10 Agentic launch orchestration for HCP engagement and market access during the ~20-launch period: importance 4 x capability 3 x feasibility 3 = 36/125; adoption partial
   - OPP11 Animal Health: turn the connected sensor and tag data estate into subscription and data services: importance 3 x capability 3 x feasibility 3 = 27/125; adoption partial
17. **record_opportunities** `` -> ok: Recorded: OPP8 Extend the gen-AI clinical study report platform into an end-to-end regulatory submission and label factory quality 80/125; OPP9 AI-enabled biol…
> **Agent:** The adoption check for trial operations is done, so I'll re-record that opportunity with the result.
   - OPP12 Agentic clinical trial operations: site selection, enrolment forecasting and dropout prevention across the Phase 3 portfolio: importance 4 x capability 4 x feasibility 3 = 48/125; adoption partial
18. **record_opportunities** `` -> ok: Recorded: OPP12 Agentic clinical trial operations: site selection, enrolment forecasting and dropout prevention across the Phase 3 portfolio quality 48/125. — why: The adoption check for trial operations is done, so I'll re-record that opportunity with the result.
   - OPP8 -> prioritize: Highest score. A proven, in-house platform exists (CSR drafting 180 to 80 review hours, self-reported). Extending it to the wider submission chain speeds filing for ~20 launches, …
   - OPP12 -> prioritize: Trial speed directly pulls revenue forward. Merck already uses AI here, so the work is integration with the Google agentic platform and data modernization, plus measurement. Outco…
   - OPP9 -> deprioritize: Plausible link to the $3B savings and Qlex supply, but there is no evidence of Merck & Co. results or a named program, and validated-state change control is slow. Revisit after a …
   - OPP10 -> deprioritize: Field chatbot and Google intent exist but no launch-specific evidence or metrics. Pricing and access policy matter more than engagement tooling. Fold into the Google platform road…
   - OPP11 -> deprioritize: Real Box 3 candidate but small next to the ~$30B Keytruda gap. Whether analytics use ML or rules is unknown, and data-service revenue is unproven. Run as a small lean experiment o…
   - OPP1 -> reject: Superseded by OPP8 (same idea, adoption-checked).
   - OPP2 -> reject: Superseded by OPP12 (adoption-checked).
   - OPP3 -> reject: Superseded by OPP9.
   - OPP4 -> reject: Superseded by OPP10.
   - OPP5 -> reject: Superseded by OPP11.
   - OPP6 -> reject: Weak value: current offering covers three drugs, two already generic-exposed. Cash-pay discounts are small against revenue, and the federal TrumpRx platform already provides the c…
   - OPP7 -> reject: Merck already has Variational, Mayo and two in-house foundation models with no measured results yet. More deals will not change the 2028 cliff. Measure existing bets first.
19. **decide_opportunities** `` -> ok: Decided: OPP8 prioritize; OPP12 prioritize; OPP9 deprioritize; OPP10 deprioritize; OPP11 deprioritize; OPP1 reject; OPP2 reject; OPP3 reject; OPP4 reject; OPP5…
- **REPLAN:** [done] Identify entity | [done] Research business, AI adoption, patent cliff, pricing | [done] Adoption checks for CSR/regulatory, manufacturing, animal health, commercial, trial ops | [done] Score and decide opportunities | [doing] Write report
  - added: Identify entity; Research business, AI adoption, patent cliff, pricing; Adoption checks for CSR/regulatory, manufacturing, animal health, commercial, trial ops; Score and decide opportunities
  - dropped: Identify entity (Merck & Co. chosen; KGaA alternative); Research AI/digital in R&D, clinical trials, manufacturing, commercial; Research competitors and Keytruda LOE / subcutaneous strategy; Check existing adoption of key technologies; Technology maturity (research_trend); Score opportunities, decide, finance if justified
> **Agent:** I'll write the report now, with the independent check.
    - report: Writing brief
    - report: Writing technology
    - report: Writing recommendations
    - report: Writing the implementation blueprint for recommendation 1
    - report: Writing the implementation blueprint for recommendation 2
    - report: Writing the implementation blueprint for recommendation 3
    - report: Writing the roadmap, outlook and final recommendation
    - report: Checking draft 1: claim by claim
    - report: Revising: 2 problems
    - report: Writing brief
    - report: Writing technology
    - report: Writing recommendations
    - report: Writing the implementation blueprint for recommendation 1
    - report: Writing the implementation blueprint for recommendation 2
    - report: Writing the roadmap, outlook and final recommendation
    - report: Checking draft 2: claim by claim
   - report saved (18e9020e37f140c0bc570a4edbb3c4da)
20. **write_intelligence_report** `` -> ok: Report written in 2 draft(s). Checker: 2 problems still flagged. — why: I'll write the report now, with the independent check.
> **Agent:** I've written the report for Merck & Co. The independent checker fully supported only 43% of the 35 facts and interpretations it checked, and it flagged two claims as unsupported. I couldn't rewrite the report, because both permitted drafts are used. **Which Merck:** I assumed Merck & Co. (MSD outside the US and Canada). It had about $65B of sales in FY2025. The alternative is Merck KGaA of Germany, which has about €21B of sales. I left out all KGaA evidence, including its digital-twin work. **What I found** - **The central problem:** Keytruda was about half of sales ($31.7B in FY2025). Merck'…
- tokens this message: 659,437 in, 115,597 out, 531,201 cached reads (40% of the cap)