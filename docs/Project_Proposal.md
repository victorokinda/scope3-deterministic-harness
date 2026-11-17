# 

# Automating Corporate Scope 3 Disclosures via Applied Agentic AI

### **Victor Okinda**

### **Capstone Mentor: Prof. Kristyn Noeth**

Master of Science in Energy Policy and Climate, Advanced Academic Programs, Krieger School of Arts and Sciences Johns Hopkins University

AS.425.800: Research Design for Capstone Projects in Energy and Environmental Sciences

### 

14 August  2026

### 

## **Introduction**

### **Context and Significance**

#### **Regulatory pressure**

Corporate sustainability reporting is shifting from voluntary disclosure toward legally mandated reporting. The European Union’s Corporate Sustainability Reporting Directive entered into force in January 2023, with large companies beginning to report fiscal year 2024 data in 2025 (Noeth, 2024; Aligned Incentives, 2024). California’s Climate Corporate Data Accountability Act requires covered companies to report Scope 1 and 2 emissions beginning in 2026 and Scope 3 emissions beginning in 2027 (Aligned Incentives, 2024). The International Sustainability Standards Board’s IFRS S1 and IFRS S2 standards became effective in January 2024 and provide a global baseline for climate-related financial disclosures (Aligned Incentives, 2024).

Additional requirements are being introduced through the EU Corporate Sustainability Due Diligence Directive, the US Securities and Exchange Commission’s climate disclosure rule, the United Kingdom’s Sustainability Disclosure Requirements, Australia’s climate-related financial disclosure regime, and Brazil’s adoption of ISSB standards (Noeth, 2024; Aligned Incentives, 2024). Together, these measures increase the pressure on corporations to produce consistent and supportable emissions data.

#### **Assurance requirements**

Mandatory disclosure is increasingly accompanied by third-party assurance. Limited assurance is the initial level of verification required under several sustainability reporting frameworks. It involves procedures designed to determine whether anything has come to the auditor’s attention indicating that the disclosure contains material misstatements (Aligned Incentives, 2024; Amel-Zadeh & Tang, 2025). Reasonable assurance requires more extensive procedures and supports a positive opinion that the disclosure is fairly presented in all material respects (Aligned Incentives, 2024).

Standards such as ISSA 5000 and ISO 14064-3 therefore require companies to document data sources, assumptions, calculation methods, and controls. Companies that cannot substantiate their reported emissions may face legal, financial, or administrative consequences (Noeth, 2024). The reporting challenge is consequently broader than calculating emissions: companies must also maintain a traceable record that can withstand external review.

#### **The Scope 3 reporting problem**

Scope 3 emissions are often the largest component of a corporate greenhouse gas inventory, accounting for more than 90% of total emissions in some companies and as much as 98% in sectors such as retail (Aligned Incentives, 2024; Amel-Zadeh & Tang, 2025). These emissions occur across 15 upstream and downstream categories, including purchased materials, transportation, employee commuting, product use, and end-of-life treatment. Understanding these sources enables companies to identify emissions hotspots, set reduction targets, and track progress (Make it Zero, 2025).

Scope 3 emissions are harder to quantify than Scope 1 and 2 emissions because they occur at sources owned or controlled by suppliers, distributors, customers, and other third parties (Make it Zero, 2025). Companies may need data from thousands of participants across multi-tiered supply chains (Noeth, 2024; Bauer et al., 2026). Many suppliers, particularly small and medium-sized enterprises, lack the systems or expertise needed to calculate and share product-level emissions data (Bauer et al., 2026).

As a result, companies often use spend-based estimates that multiply procurement expenditure by industry-average emission factors. Although useful for screening, these estimates are affected by price changes and may have error margins of approximately ±40–60% (Axion Lab Editorial, 2026). Activity-based methods, which use physical measures such as mass, distance, or energy consumption, can provide more specific estimates but require substantially more data collection and processing.

## **Statement of Purpose and Objectives**

The purpose of this capstone project is to design and test an artificial intelligence-assisted data pipeline for activity-based, supplier specific Scope 3 emissions reporting. The proposed system will use large language models to extract relevant activity data from unstructured documents such Environmental Product Declarations (EPDs) while assigning emissions calculations to a deterministic emissions calculator. The project will assess whether this separation can reduce manual processing while preserving the traceability and repeatability required for third-party assurance.

The project has three objectives.

**Objective 1: Define the accounting and regulatory requirements.** The project will apply the GHG Protocol Scope 3 calculation framework and identify the data, documentation, and calculation requirements associated with limited or reasonable assurance. The technical prototype will be tested in one industry with sufficient publicly available supplier or product data. The final industry selection between data centers and consumer packaged goods will depend on a subsequent evaluation of available Environmental Product Declarations and Life Cycle Assessment documentation.

**Objective 2: Assess the current reporting gap.** Key informant interviews with corporate sustainability and ESG assurance professionals will examine how organizations currently calculate Scope 3 emissions, the tools they use, and the barriers they face when moving from spend-based estimates to activity-based reporting. The interviews will also identify practical performance expectations for an automated system, including accuracy, processing time, cost, traceability, and the level of human review required.

**Objective 3: Test the technical approach.** The project will configure a multi-agent retrieval-augmented generation pipeline to extract defined variables from Environmental Product Declarations or Life Cycle Assessment documents. Extracted variables will be passed to a deterministic emissions calculator based on GHG Protocol guidance. The prototype will test whether language models can process unstructured source material without controlling the final arithmetic or altering the underlying evidence.

### **Research Statement and Hypothesis**

***Research statement:** How can corporations use a multi-agent retrieval-augmented generation pipeline to simplify activity-based Scope 3 emissions reporting while maintaining the data integrity and traceability required for third-party limited assurance?*

***Hypothesis:** A system that uses language models only to extract and classify data, while reserving emissions calculations for a deterministic calculator and human review for ambiguous cases, will reduce manual processing without increasing calculation errors or weakening the audit trail.*

The anticipated result is that the proposed architecture will process unstructured Scope 3 documentation more efficiently than a fully manual workflow while producing repeatable calculations linked to identifiable source documents.

## **Literature Review**

### **Scope 3 Emissions Accounting**

The Greenhouse Gas Protocol is one of the most widely used standards for corporate greenhouse gas accounting (Wegener et al., 2019). Its methods are referenced by reporting frameworks such as the Global Reporting Initiative, CDP, the Science Based Targets initiative, and the Task Force on Climate-related Financial Disclosures. It also informs regulatory requirements, including California’s SB 253 and the US Securities and Exchange Commission’s climate disclosure rules (Noeth, 2024).

At its most basic level, emissions accounting applies the following equation (Make it Zero, 2025):

**CO₂e \= Activity Data × Emission Factor**

Activity data measure a value-chain activity, such as kilograms of material purchased, kilometres travelled, kilowatt-hours consumed, or procurement expenditure. An emission factor converts that activity into metric tonnes of carbon dioxide equivalent.

The GHG Protocol establishes a four-tier hierarchy for Scope 3 data based on specificity and accuracy (Axion Lab Editorial, 2026). Supplier-specific primary data, including product-level carbon footprints, are preferred where available. Hybrid methods combine supplier data with secondary estimates to address information gaps. Activity-based methods multiply physical quantities by industry-average emission factors. Spend-based methods apply environmentally extended input-output factors to procurement expenditure. Although spend-based estimates require less detailed information, they provide less specific results than supplier-specific or activity-based methods.

Scope 3 calculation generally follows five steps. Companies first identify the upstream and downstream categories that are relevant or material (Greenhouse Gas Protocol, n.d.). They then select an appropriate calculation method based on data availability, reporting objectives, and resource requirements (World Resources Institute & World Business Council for Sustainable Development, 2013; World Resources Institute & World Business Council for Sustainable Development, 2011). Activity data are collected from internal systems and value-chain partners, then matched with emission factors from sources such as DEFRA, ecoinvent, or the US Environmental Protection Agency (Make it Zero, 2025; Axion Lab Editorial, 2026). Finally, companies review their calculations and document assumptions, data sources, factor versions, and methodological choices to maintain a traceable record for external assurance (Make it Zero, 2025; Axion Lab Editorial, 2026).

This process becomes difficult when source data are distributed across invoices, procurement records, Environmental Product Declarations, Life Cycle Assessments, supplier reports, and other documents that differ in format and terminology. The need to extract, standardize, and validate these data creates a potential application for artificial intelligence.

### **Artificial Intelligence in ESG and Climate Disclosure**

Existing research shows that large language models can extract climate and environmental indicators from unstructured corporate documents. These indicators include reported emissions, energy consumption, and net-zero commitments. Language models can also interpret differences in terminology and language across jurisdictions and reporting formats (Bank for International Settlements, 2024).

Related research has applied automated document analysis to construction tender documents to support bottom-up Life Cycle Assessments. This approach produces activity-level information that is more detailed than top-down estimates based only on expenditure (Präger et al., 2025). These findings suggest that language models may be useful for processing the source documents required for activity-based Scope 3 calculations.

However, the literature generally treats artificial intelligence as a tool for accelerating workflows rather than producing authoritative emissions data. Reported applications include document classification, data normalization, extraction, and deduplication, with potential reductions in manual processing time of up to 40% (El Khiam & Litos, 2026). Human oversight remains necessary because the accuracy of the output depends on source-data quality, model configuration, and methodological judgment (El Khiam & Litos, 2026).

Large language models also present risks for regulated reporting. These include unsupported outputs, overconfidence (hallucination), and inconsistent results when the same task is repeated (output drift). Proposed controls include setting model temperature to zero, restricting responses through retrieval-augmented generation instructions, and using smaller models where greater output consistency is required (El Khiam & Litos, 2026; Khatchadourian & Franco, 2025). These controls may reduce variation, but they do not make language-model calculations inherently repeatable or auditable.

### **Contribution to Existing Research**

Existing literature provides established methods for Scope 3 accounting and documents the use of artificial intelligence to extract climate-related information from corporate reports. It also identifies the need for human oversight when language models are used in regulated workflows. However, the reviewed literature does not systematically test whether these tools can support activity-based Scope 3 reporting while preserving the data lineage required for limited assurance.

This project addresses that gap by evaluating a “Deterministic Divide” between document interpretation and emissions calculation. Under this approach, language models will extract and classify defined variables from unstructured supply-chain documents. A separate deterministic calculator will perform the emissions calculations, while ambiguous cases will be referred for human review.

The study will assess this approach through key informant interviews and technical prototype testing. The interviews will identify current reporting barriers and acceptable performance criteria. The prototype will test extraction accuracy, processing time, repeatability, and calculation errors against a manually prepared reference dataset. The contribution is therefore an empirical assessment of whether a controlled language-model workflow can assist activity-based Scope 3 reporting without assigning final calculation authority to the model.

## **Methods**

### **Overall Research Design**

This project will use a two-phase mixed-methods design. The first phase will consist of qualitative key informant interviews to identify current Scope 3 reporting bottlenecks and define practical performance criteria for the prototype. The second phase will involve technical testing of a modular proof of concept that extracts activity data from unstructured documents and passes the extracted variables to a deterministic emissions calculator.

The interview findings will inform the prototype’s evaluation criteria, including extraction accuracy, processing time, traceability, cost implications, and the amount of human review required.

### **Key Informant Interviews**

The study will recruit two groups of participants. The first will include approximately 5–10 chief sustainability officers or designated staff from companies subject to emerging climate-disclosure requirements. The second will include approximately 5–10 professionals working in ESG compliance, accounting, auditing, law, or climate consulting.

Participants will be selected through purposive sampling and will be required to have at least five years of experience in corporate sustainability reporting, carbon accounting, or financial assurance. This approach is intended to obtain informed perspectives from both reporting organizations and the professionals who advise or audit them.

Each participant will complete a 30-minute semi-structured interview by Zoom using a standardized interview guide. Questions will examine current Scope 3 reporting methods, the use of spend-based and activity-based calculations, existing software or in-house tools, manual processing requirements, data-quality problems, assurance expectations, and acceptable performance thresholds for an automated system.

Interviews will be recorded with participant consent, transcribed, and anonymized to protect individual and corporate confidentiality. Because this phase involves primary data collection, a protocol was submitted to the Johns Hopkins University Institutional Review Board and the IRB application has been approved (eHIRB ID: HIRB00024150). The interview questions will focus on organizational processes and professional experience rather than sensitive personal information.

### **Technical Prototype**

#### **Data Sources and Sampling**

Confidential corporate supply-chain data may not be available within the project period. The technical test will therefore use publicly available Environmental Product Declarations and Life Cycle Assessments. One industry, either data centers or consumer packaged goods, will be selected based on the availability and completeness of suitable documents.

The prototype will be tested on a purposive sample of approximately 30–50 documents. The sample will include documents of different lengths, manufacturer formats, terminology, and table structures to represent the variation found in Scope 3 source records.

 Specific parameters for document inclusion will be established following the sectoral selection; these criteria will encompass publication recency, linguistic requirements, relevant life-cycle boundaries, and the explicit disclosure of Global Warming Potential metrics

#### **Prototype Operation**

The prototype will be configured using an agent-orchestration framework e.g. Langchain or low-code visual builder e.g. dify.ai rather than developed entirely from scratch. The retrieval-augmented generation pipeline will be limited to locating and extracting predefined variables from the selected documents. These may include product name, declared unit, material quantity, life-cycle boundary, and Global Warming Potential expressed in kilograms of carbon dioxide equivalent.

The extracted data will be stored in a structured format and passed to a deterministic calculator based on GHG Protocol calculation guidance. The language model will not perform the final arithmetic. Each output will retain a link to the source document and the location from which the variable was extracted. Cases that are missing, inconsistent, or ambiguous will be flagged for human review rather than inferred by the system.

## **Plan for Analysis**

### **Qualitative Analysis**

Interview transcripts will be anonymized and analyzed through thematic coding. A large language model may assist with initial coding and the grouping of repeated responses, but the final themes will be reviewed manually against the transcripts.

The analysis will focus on four areas: current limitations of spend-based reporting; failure points when organizations attempt to adopt activity-based methods; the time and effort required to collect, normalize, and validate supplier data; and the accuracy, traceability, and assurance requirements expected of an automated system. The findings will be used to refine the prototype’s design and evaluation criteria.

### **Quantitative Analysis**

A manually verified reference dataset will be created before the automated test. Each sampled document will be reviewed, and the required variables will be entered into a master dataset. A second manual check will be used to resolve unclear entries and reduce transcription errors. This dataset will serve as the ground-truth baseline.

The same documents will then be processed through the automated pipeline. Extracted variables, source locations, review flags, and calculated emissions will be logged and compared with the reference dataset.

Extraction performance will be assessed using precision, recall, overall accuracy, and error rate. Processing time will be compared with the time required for manual extraction. Repeatability will be tested by processing the same documents more than once and comparing the resulting outputs. The deterministic calculator will be evaluated separately to confirm whether identical inputs produce identical results and whether any arithmetic errors occur.

The prototype will also record the proportion of documents requiring human review and the reasons for referral, such as missing values, conflicting units, unclear system boundaries, or unsupported model outputs.

The initial performance target is greater than 95% extraction accuracy and no arithmetic errors in the deterministic calculation layer. The aforementioned performance targets remain subject to revision pending the results of the key informant interviews, which will determine their alignment with professional assurance and sectoral standards.

## **Expected Findings**

The market review is expected to show that many organizations continue to rely on spend-based Scope 3 estimates because existing enterprise systems and carbon-accounting platforms are not designed to process large volumes of unstructured supplier documentation. The interviews may also indicate that the shift to activity-based reporting is constrained by incomplete supplier data, inconsistent document formats, and the staff time required to normalize and validate inputs.

The key informant interviews are expected to identify manual data extraction and review as significant contributors to the cost and duration of Scope 3 reporting. They may also show that assurance professionals place greater value on traceability, repeatability, and clear exception handling than on complete automation.

The technical prototype is expected to demonstrate that a retrieval-augmented generation pipeline can extract defined variables from Environmental Product Declarations and Life Cycle Assessments with high accuracy. The deterministic calculation layer is expected to eliminate arithmetic variation when identical inputs are provided. Some documents will likely require human review because of missing values, unclear units, inconsistent life-cycle boundaries, or ambiguous formatting.

The findings will be used to assess whether the proposed Deterministic Divide offers a practical method for reducing manual processing while preserving source traceability and calculation consistency.

## **Planned Deliverables**

The primary deliverable will be a 40–60-page academic capstone report. It will present the regulatory and accounting context, literature review, interview findings, prototype design, testing results, and an assessment of the proposed architecture.

The second deliverable will be a modular proof-of-concept repository containing the document-extraction workflow, structured output format, deterministic calculation layer, test dataset, and evaluation results. The repository will demonstrate the end-to-end processing of a sample of Environmental Product Declarations or Life Cycle Assessments from the selected industry.

The final deliverable will be a slide presentation and oral briefing summarizing the research question, methods, principal findings, prototype performance, limitations, and conclusions.

## **Timeline**

The project will be completed over 16 weeks, from August 31 to December 21, 2026\. Qualitative research and technical development will proceed in parallel so that interview findings can inform the prototype’s evaluation criteria.

| Period | Activities |
| ----- | ----- |
| **Late August–September** | Complete the literature review and research design; select the industry and document sample; prepare the interview guide and IRB submission; recruit key informants; define the prototype’s extraction variables and data structure. |
| **October–November** | Conduct and transcribe interviews; configure the retrieval-augmented generation pipeline; build the deterministic calculation layer; prepare the manually verified reference dataset; test extraction accuracy, repeatability, processing time, and exception handling. |
| **November–December** | Analyze interview and prototype results; integrate qualitative and quantitative findings; draft and revise the capstone report; complete mentor and peer review; finalize the technical repository and presentation. |

## **References**

1. Noeth, K. (2024). *The ESG and Sustainability Deskbook for Business: A Guide to Policy, Regulation, and Practice*. Apress. [https\://doi.org/10.1007/979-8-8688-0261-4](https://doi.org/10.1007/979-8-8688-0261-4)   
2. Aligned Incentives. (2024). *Decoding mandatory Scope 3 reporting: A global overview of regulations for companies*. Aligned Incentives LLC. [https\://alignedincentives.com/download/decoding-mandatory-scope-3-reporting-a-global-overview-of-regulations-for-companies/](https://alignedincentives.com/download/decoding-mandatory-scope-3-reporting-a-global-overview-of-regulations-for-companies/)   
3. Amel-Zadeh, A., & Tang, Q. (2025). Managing the shift from voluntary to mandatory climate disclosure: The role of carbon accounting. *The British Accounting Review*, *57*(1), 101594\. [https\://doi.org/10.1016/j.bar.2025.101594](https://doi.org/10.1016/j.bar.2025.101594)   
4. Make it Zero. (2025). *Driving Best Practice Scope 3 Accounting in the Home Improvement Retail Sector* (EDRA/GHIN Scope 3 Accounting Guide, June 2025). [https\://www\.makeit-zero.com/sites/default/files/2025-06/Make%20it%20Zero%20Scope%203%20Accounting%20Guide-2025-v2.pdf](https://www.makeit-zero.com/sites/default/files/2025-06/Make%20it%20Zero%20Scope%203%20Accounting%20Guide-2025-v2.pdf)   
5. Bauer, R., Radojcic, T., Herold, D. M., & Kummer, S. (2026). Exploring the development of Scope 3 emissions reporting: Evidence from global logistics companies. *Cleaner Logistics and Supply Chain*, *18*, 100304\. [https\://doi.org/10.1016/j.clscn.2026.100304](https://doi.org/10.1016/j.clscn.2026.100304)   
6. Axion Lab Editorial. (2026, June 13). *Spend-based vs activity-based Scope 3: when each is defensible*. Axion Lab. [https\://axionlab.ai/blog/location-based-vs-market-based-scope-2-which-to-report](https://axionlab.ai/blog/location-based-vs-market-based-scope-2-which-to-report)   
7. Wegener, M., Labelle, R., & Jerman, L. (2019). Unpacking carbon accounting numbers: A study of the commensurability and comparability of corporate greenhouse gas emission disclosures. *Journal of Cleaner Production*, *211*, 652–664. [https\://doi.org/10.1016/j.jclepro.2018.11.109](https://doi.org/10.1016/j.jclepro.2018.11.109)   
8. Greenhouse Gas Protocol. (n.d.). *GHG Inventory: Scope 3* \[Training Slide Deck\]. World Resources Institute & World Business Council for Sustainable Development. [https\://ghgprotocol.org](https://ghgprotocol.org)   
9. World Resources Institute & World Business Council for Sustainable Development. (2013). *Technical Guidance for Calculating Scope 3 Emissions (version 1.0): Supplement to the Corporate Value Chain (Scope 3\) Accounting & Reporting Standard*. WRI/WBCSD & Carbon Trust. [https\://ghgprotocol.org/scope-3-calculation-guidance-2](https://ghgprotocol.org/scope-3-calculation-guidance-2)   
10. World Resources Institute & World Business Council for Sustainable Development. (2011). *Calculation Guidance for Implementing the GHG Protocol Corporate Value Chain (Scope 3\) Accounting & Reporting Standard* (Draft for Public Comment). [http\://www\.ghgprotocol.org](http://www.ghgprotocol.org)   
11. Bank for International Settlements. (2024). *Project Gaia: Enabling climate risk analysis using Generative AI*. BIS. [https\://www\.bis.org/publ/othp84.pdf](https://www.bis.org/publ/othp84.pdf)   
12. Präger, L., Woytowicz, J., Reitberger, R., & Lang, W. (2025). LCA-based calculation of GHG Protocol Scope 3: A bottom-up approach to determine GHG emissions of the construction activity of municipalities. *Building and Environment*, *285*, 113502\. [https\://doi.org/10.1016/j.buildenv.2025.113502](https://doi.org/10.1016/j.buildenv.2025.113502)   
13. El Khiam, S., & Litos, L. (2026). Industry Perspectives on Scope 3 Emissions Reduction in Manufacturing: Challenges, Opportunities, and the Role of AI. *Cleaner Manufacturing*, 100006\. [https\://doi.org/10.1016/j.clman.2026.100006](https://doi.org/10.1016/j.clman.2026.100006)    
14. Khatchadourian, R., & Franco, R. (2025). *LLM output drift: Cross-provider validation & mitigation for financial workflows* (arXiv:2511.07585). arXiv. [https\://doi.org/10.48550/arXiv.2511.07585](https://www.google.com/search?q=https://doi.org/10.48550/arXiv.2511.07585) 

