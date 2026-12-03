**Unified Revised Simplified Build Plan**  
**Architecture:** 

* Scripts & calculations \- python  
* CLI & Web UI (streamlit)

**Process:**

1. **Ingestion** (master spec: Preserve document, supplier, unit, boundary, and original-source context before interpretation)  
1. Ledger ingestion  
   1. Accept different formats for procurement ledgers  
   2. Process item by item  
   3. Look for physical units e.g. mass, pieces, length, area, volume etc.   
   4. Look for unit price / total price  
   5. Other important data points: purchase date, description, currency  
   6. Find relevant EEIO factors and build a EEIO reference.  
   7. Every metric/ indicator / variable must be traced back and documented; decisions and choices around selection of parameters passed on to calculators must be documented and the sources cited for provenance.  
   8. Data point linking the item to an EPD or PCF \- could be an unique ID to query the dB  
2. EPD, PCF,PER ingestion  
   1. Use docking  
   2. Extract information retaining ordering of tables columns and rows  
   3. Read charts \- especially pie charts and bar charts  
   4. Extract indicators and watch out for boundaries and units  
   5. Every metric/ indicator / variable must be traced back and documented; decisions and choices around selection of parameters passed on to calculators must be documented and the sources cited for provenance.  
   6. These are stored in a db and versioned so that ingestion doesn’t need to happen on every single run, but instead subsequent runs can simply fetch from db.  
2. **KIE and Climate Reasoning** ( Using an AI agent to understand EPDs/PERs/PCFs etc; master spec: schema constrained semantic extraction- Extract only fields required by the user decision; retain source spans, epistemic status, and uncertainty, preserve explicit 'MND'/'INA' declarations without zero-coercion, and prohibit all in-model arithmetic.)  
   1. Extraction loop \- extract correct values from ingested documents, use skill files to interpret extracted results; skill files are written per document type/ category and can be ranked.  
   2. Judging loop (master spec:*Evaluate source integrity, claim support, coverage, variation, and cross-theme distinction; log bounded repair decisions* since  Credible results require traceable evidence and scoped human review.)- review results and evidence package (provenance package) and determine whether the results can be trusted based on a judgement criteria. Main criteria linked to completeness of the provenance package.  
   3. Call various tools/scripts to convert units appropriately and then call the supplier \-specific emissions calculator.  
        
3. **Deterministic Calculators** (all emission calculators follow GHGProtocol Methods; all calculations are performed using deterministic scripts and not LLM inference)  
- For all calculations, only proceed when the provenance package is complete (passed the judge loop) \- metric / indicators/ variables etc have complete citation and the KIE decisions regarding choices of calculator, metric, method, conversions etc are adequately documented.  
- Other supporting calculators here are mainly for unit conversion. The KIE process determines the right calculator to call for each conversion process.


1. Baseline \- spend-based calculation  
   1. Use the spend amount and the EEIO factors to calculate spend-based emissions  
2. Supplier-specific product/activity level calculation  
   1. Use the KIE outputs to calculate supplier specific product-level emissions using the GHGProtocol formula; 

      

4. **HITL & Results**  
1. Visual HITL workbench for reviewing results that couldn’t be processed automatically.  
2. This page also has the interface for ground-truthing / annotation \- a huma review of everything / or  a sample of the corpus of EPD/PCF and validating the extraction (.i.e \- counterchecking the judges judgement and providing a human baseline)

**Additional Notes:**  
**User Interface:**   
using streamlit to create a tabbed wizard interface to run you through; (every element of the UI should be configurable through a [config.js](http://config.js) file or similar.

1. Configure project, then  
2. Load ledger file and preview it; then  
3. Load EPD’s PCFs PER etc by selecting a folder; then  
4. KIE extraction & calculation (no inputs) \- progress bar and log stream of the decisions taken as it iterates through the ledger and interprets documents and performs calculations.  
5. Human in the loop (HITL) workbench \- For resolving issues where it is uncertain for human intervention  
6. Results  
   

**Project Configurations:**  
Default \- default run, no additional unnecessary data is logged or documented  
Optimization \- CLI first run orchestrated by an AI agent, running and checking different KIE results against different KIE skill files, updating and comparing the results and improving the skill files.  
Capstone \- A version of the run that evaluates the pipeline end to end. Generates different performance metrics dissaggregated by corpus type (standard construction EPD vs IT PCF etc. ), runs the same material through different model types (high perfomance/frontier, mid-tier, budget), it generates artefacts to incorporate into my capstone report covering the method section, results and discussion.   
On the first run, the default will be run to make sure things work and establish a baseline, then the optimization run will go next, running it until we hit a performance target which can be defined in the project configuration tab. Then capstone will be run to perform an evaluation for reporting back to the capstone.

**Provenance and Lineage** (master spec: Preserve immutable inputs, transformation logs, provenance links, and reviewer decisions for assurance.)

* Provenance package at ingestion is mostly concerned with document sources and being able to trace back where a variable or number came from.   
* Provenance package at the KIE stage is most concerned with documenting the choices and decisions around interpretation of the metrics extracted at ingestion. Combined the 2 provide clear lineage for calculations by the deterministic calculators.