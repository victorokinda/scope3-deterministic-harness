# Selecting GWP factors from environmental product declarations and product carbon footprints

**Extraction rule.** Use the product category and the declaration’s programme and edition to identify what the source measured. Use the reporting purpose to select the required indicator, life-cycle boundary, and unit. Accept a value only when all three match, directly or through a documented conversion allowed for that purpose. If the purpose is unspecified, retain the original reported values and leave the selected factor open. This is a recommended extraction procedure drawing on the named standards and programme rules below. [IES][ref-IES] · [ISO][ref-ISO] · [SE][ref-SE] · [PACT][ref-PACT]

## 1. Define the output before reading the results table

Write the target as a single sentence. For example, “Extract the declared total climate impact of producing one tonne of this steel wire, from raw-material supply through the factory gate.” That instruction specifies GWP-total, A1–A3, and kg CO₂e per tonne. “Extract the carbon footprint of steel wire” leaves all three choices open. For a regulated declaration, procurement threshold, or corporate inventory, record the governing framework, jurisdiction, reporting year, and exact field name. A specified field takes precedence over a generic internal default. [IES][ref-IES] · [SE][ref-SE] · [Wire][ref-Wire] · [BOUND][ref-BOUND]

## 2. Identify the indicator

| Requested result | Select | Interpretation |
|---|---|---|
| Declared total climate impact under EN 15804+A2 | **GWP-total** | Sum of GWP-fossil, GWP-biogenic, and GWP-luluc (land use and land-use change). The “total” applies within the chosen module or modules. A1–A3 is still a partial life cycle. [IES][ref-IES] · [ISO][ref-ISO] |
| Fossil component | **GWP-fossil** | Select for an explicitly fossil-component request. This omits the separately characterized biogenic and land-use contributions. Even a metal product can have both. [IES][ref-IES] · [Wire][ref-Wire] |
| Climate impact with biogenic CO₂ uptake and release given zero weight | **GWP-GHG**, where the programme defines it this way | The International EPD System sets the characterization factor for biogenic CO₂ to zero. Biogenic methane still contributes. Boverket also recognizes the label GWP-IOBC for its building declaration. Confirm an unfamiliar alias in the source. [IES][ref-IES] · [SE][ref-SE] |
| Supplier PCF or partial PCF | **The exact supplier field whose definition matches the request** | ISO 14067 covers both full and partial footprints. A label such as “kg CO₂e per unit” establishes neither the life-cycle boundary nor the treatment of uptake. PACT v3 distinguishes PCFs including and excluding biogenic CO₂ uptake. [ISO][ref-ISO] · [PACT][ref-PACT] |

## 3. Apply the rule for the reporting purpose

**Procurement or EPD comparison.** Match the tender’s named method, indicator, stages, unit, and performance specification. Where the request explicitly calls for EN 15804+A2 GWP-total at A1–A3, extract that row and column. An older EPD with a single “GWP” row needs a method check before use. For comparisons, verify equivalent function or technical performance as well as the units. Two concrete mixes with the same volume may serve different strength requirements. [SE][ref-SE] · [GSA][ref-GSA]

**Corporate Scope 3 purchases.** Categories 1 and 2 use upstream cradle-to-gate emissions for purchased goods and capital goods, respectively. A1–A3 is a candidate boundary for a construction product. Under §6.5 of the Scope 3 Standard, report CO₂ from biomass combustion or biodegradation separately, and retain applicable methane, nitrous oxide, and processing and transport emissions in scope. GWP-GHG can be suitable after checking land-use impacts, removals, and boundary alignment. GWP-fossil alone drops additional contributions. A difference between two net GWP indicators cannot establish gross biogenic CO₂ emissions for separate reporting. For covered agricultural value chains, check the Land Sector and Removals Standard effective 1 January 2027 and its applicability guidance. [BOUND][ref-BOUND] · [S3][ref-S3] · [IES][ref-IES] · [LSR][ref-LSR]

**Building assessments.** Boverket directs users to GWP-GHG or GWP-IOBC for the A1–A3 product-stage input to Sweden’s building climate declaration. For a RICS whole-life assessment, §6.3.5 generally uses GWP-total and prescribes separate treatment of sequestered biogenic carbon in A1–A3 and B5. The RICS upfront result excludes biogenic carbon stored in products incorporated into the asset. Keep module D, which covers impacts beyond the asset system boundary, separate from the A–C result. The same timber EPD can therefore supply different values for different assessments. [SE][ref-SE] · [RICS][ref-RICS]

**Supplier PCF exchange.** When the recipient requests a PACT v3 footprint excluding biogenic CO₂ uptake, select the supplier’s corresponding PACT field. Applicable land-use change and biogenic non-CO₂ emissions still contribute. A declaration that only reports total, fossil, and biogenic GWP does not establish the PACT value without enough detail to reconcile the methods. For chemical PCFs, consult the joint TfS–PACT guide when translating between the two schemes. [PACT][ref-PACT] · [TfS][ref-TfS]

## 4. Check the product category

Read the product category rules (PCR), complementary PCR, or sector guidance cited by the source declaration. Record the edition actually used. The following examples illustrate checks that can change the selected value or its denominator.

| Category | Rule or source to inspect | Extraction check |
|---|---|---|
| Concrete and precast elements | Construction PCR 2019:14 and complementary EN 16757 rules in the International EPD System | Match product, strength class, modules, and denominator. A procurement limit per m³ must be tested against an equivalent mix and unit. The cited GSA specification is a dated example. [Concrete][ref-Concrete] · [GSA][ref-GSA] |
| Timber and wood-based products | Construction PCR and the applicable EN 16485 wood rules | Retain the product and packaging carbon content where declared, along with the climate indicator rows. A negative A1–A3 total can reflect carbon stored at the gate. Include the later modules and storage treatment required by the assessment before drawing a whole-life conclusion. [Wood][ref-Wood] · [IES][ref-IES] · [RICS][ref-RICS] |
| Steel and other manufactured materials with packaging | Source declaration, contents table, and programme indicator definitions | Check for biogenic packaging and other upstream contributions even if the product itself has no biogenic carbon. The worked example below shows the resulting difference. [Wire][ref-Wire] · [IES][ref-IES] |
| PV modules | Applicable PV complementary PCR, including NPCR 029 where cited | Keep manufacturing impacts per module or per rated capacity distinct from impacts per kWh generated. Conversion to an electricity footprint requires an appropriate system boundary and generation assumptions, including location, degradation, and operating life. [PV][ref-PV] · [Solar][ref-Solar] |
| Electrical equipment | PEP ecopassport PCR edition and product-specific rules cited in the profile | Read the total climate-change row and the stage column separately. For a manufacturing-only request, a life-cycle total that includes electricity during use has the wrong boundary. Check any additional GWP indicator against its definition. [PEP][ref-PEP] |
| Chemicals and agricultural inputs | Supplier’s stated sector rules, named PCF methodology, and applicable inventory standard | For chemicals, check the TfS–PACT mapping where relevant. For agricultural inputs, confirm inclusion of relevant non-CO₂ gases and land-use effects before using a fossil-only or uptake-excluding figure. [TfS][ref-TfS] · [PACT][ref-PACT] · [S3][ref-S3] · [LSR][ref-LSR] |

## 5. Resolve omissions and conversions

1. **Missing total.** Under the EN 15804+A2 definition, calculate GWP-total from fossil + biogenic + luluc only when all three belong to the same product, unit, method, and modules. Retain the signed values and allow for published rounding. [IES][ref-IES]
2. **Missing GWP-GHG.** Use a fallback prescribed by the receiving programme when available. Boverket provides one for its A1–A3 declaration. Record it as a programme-specific calculation. For a general GWP-GHG field, subtracting the entire GWP-biogenic component can remove biogenic methane as well as CO₂. If the flows cannot be separated and no applicable fallback exists, flag the requested factor as unavailable. [SE][ref-SE] · [IES][ref-IES]
3. **Missing or overlapping modules.** Use the A1–A3 subtotal once, or sum A1, A2, and A3 when all three are available on the same basis. Never add the subtotal to its components. Keep “not declared” distinct from zero. When a supplier gives only a cradle-to-grave total, request the production-stage breakdown before using it as a purchase-stage factor. [SE][ref-SE] · [Wire][ref-Wire] · [BOUND][ref-BOUND]
4. **Different denominator.** Divide the reported impact by the number of target units in the declared unit. For mass-to-volume conversion, obtain a documented product-specific density. For unit-to-mass conversion, obtain the declared product mass. Preserve the original factor, conversion input, and arithmetic. A conversion per kg cannot establish equivalent function across products. [SE][ref-SE] · [Wire][ref-Wire] · [GSA][ref-GSA]

## 6. Worked extraction from one steel wire EPD

TW1061T declares a reference flow of **1,000 kg of steel wire**. Its results table gives A1–A3 GWP-total of **3,030**, GWP-fossil of **3,050**, and GWP-GHG of **3,070 kg CO₂e** per declared unit. The steel has zero declared biogenic carbon. The cardboard packaging contains **11.03 kg C** per declared unit. [Wire][ref-Wire]

| If the target asks for… | Record per kg of wire |
|---|---:|
| EN 15804+A2 declared total, A1–A3 | **3.03 kg CO₂e/kg** |
| Fossil component, A1–A3 | **3.05 kg CO₂e/kg** |
| Boverket product-stage input, A1–A3, assuming the EPD otherwise qualifies | **3.07 kg CO₂e/kg** |

Each value comes from dividing the appropriate published row by 1,000. The same declaration reports module D separately. Including that value would change the boundary of all three answers. [Wire][ref-Wire] · [SE][ref-SE]

**Minimum extraction record.** Keep the product and supplier, declaration ID and revision, source page or table, PCR and edition, original indicator and footnote, method and time horizon where stated, modules, original unit and value, target framework and unit, conversion or fallback, and selected factor. Mark the outcome **reported**, **calculated**, or **unavailable**. A reviewer should be able to reproduce the result from the cited declaration and the selection rule.

## Source register

The links below were opened and checked against the cited definitions, instructions, or data tables on 23 November 2026. Category registry entries establish which complementary rule applies. The detailed indicator and reporting instructions come from the programme or reporting-method sources cited alongside them.

- **IES** — [International EPD System, GPI 5, climate change indicators and biogenic carbon accounting](https://environdec.com/services/environmental-performance-indicators/gpi-5/indicators-of-environmental-impact)
- **SE** — [Boverket, choosing climate data and locating the A1–A3 value in an EPD](https://www.boverket.se/sv/klimatdeklaration/gor-sa-har/underlag/klimatdata-till-berakningen/)
- **RICS** — [RICS, Whole life carbon assessment for the built environment, 2nd ed., §§2.1 and 6.3.5](https://www.rics.org/content/dam/ricsglobal/documents/standards/Whole_life_carbon_assessment_PS_Sept23.pdf)
- **S3** — [GHG Protocol, Corporate Value Chain (Scope 3) Standard, §6.5](https://ghgprotocol.org/sites/default/files/standards/Corporate-Value-Chain-Accounting-Reporing-Standard_041613_2.pdf?refsite=undefined)
- **BOUND** — [GHG Protocol, minimum boundaries for Scope 3 categories, Table 5.4](https://ghgptechassistance.zendesk.com/hc/en-us/articles/37916158806804-What-are-the-minimum-and-optional-boundaries-of-each-scope-3-category)
- **PACT** — [PACT Methodology v3.0, Table 3 and §3.3.2.4](https://docs.carbon-transparency.org/ref/methodology/pact-methodology-v3.0.pdf)
- **ISO** — [ISO 14067:2018, official scope and partial product footprints](https://www.iso.org/standard/71206.html?browse=tc)
- **Concrete** — [International EPD System, concrete and concrete elements, EN 16757](https://www.environdec.com/pcr-library/pcr2019-14-c-pcr-003)
- **Wood** — [International EPD System, wood and wood-based products, EN 16485](https://www.environdec.com/pcr-library/pcr_63f99da5-e759-4eca-7311-08dedb4bc0b8)
- **PV** — [International EPD System, complementary PCR for photovoltaic modules](https://www.environdec.com/pcr-library/pcr_d2322eee-828a-4995-31a7-08da281808ad)
- **Solar** — [EPD Norway, NPCR 029, electricity output assumptions](https://www.epd-norge.no/getfile.php/1323443-1650542497/PCRer/NPCR%20029%202022%20Part%20B%20for%20photovoltaic%20modules%203103%202022.pdf)
- **PEP** — [PEP ecopassport, PCR edition 4, environmental impact indicators](https://pep-ecopassport.org/site/wp-content/uploads/2026/06/PCR-4-ed4-EN-2021-09-06-PCR-edition-4.pdf)
- **TfS** — [PACT and Together for Sustainability, joint guidance on PCF differences](https://www.carbon-transparency.org/news/tfs-and-pact-joint-guide)
- **LSR** — [GHG Protocol, Land Sector and Removals Standard FAQ, questions 5–7](https://ghgprotocol.org/blog/frequently-asked-questions-land-sector-and-removals-lsr-standard)
- **GSA** — [U.S. GSA, September 2022 concrete specification, mix and strength requirements](https://www.gsa.gov/cdnstatic/Low%20embodied%20carbon%20concrete%20SOW%20language-Sept%202022.pdf)
- **Wire** — [International EPD System, TW1061T, EPD-IES-0032747:002, content and environmental results tables](https://www.environdec.com/library/epd32747)

[ref-IES]: https://environdec.com/services/environmental-performance-indicators/gpi-5/indicators-of-environmental-impact
[ref-SE]: https://www.boverket.se/sv/klimatdeklaration/gor-sa-har/underlag/klimatdata-till-berakningen/
[ref-RICS]: https://www.rics.org/content/dam/ricsglobal/documents/standards/Whole_life_carbon_assessment_PS_Sept23.pdf
[ref-S3]: https://ghgprotocol.org/sites/default/files/standards/Corporate-Value-Chain-Accounting-Reporing-Standard_041613_2.pdf?refsite=undefined
[ref-BOUND]: https://ghgptechassistance.zendesk.com/hc/en-us/articles/37916158806804-What-are-the-minimum-and-optional-boundaries-of-each-scope-3-category
[ref-PACT]: https://docs.carbon-transparency.org/ref/methodology/pact-methodology-v3.0.pdf
[ref-ISO]: https://www.iso.org/standard/71206.html?browse=tc
[ref-Concrete]: https://www.environdec.com/pcr-library/pcr2019-14-c-pcr-003
[ref-Wood]: https://www.environdec.com/pcr-library/pcr_63f99da5-e759-4eca-7311-08dedb4bc0b8
[ref-PV]: https://www.environdec.com/pcr-library/pcr_d2322eee-828a-4995-31a7-08da281808ad
[ref-Solar]: https://www.epd-norge.no/getfile.php/1323443-1650542497/PCRer/NPCR%20029%202022%20Part%20B%20for%20photovoltaic%20modules%203103%202022.pdf
[ref-PEP]: https://pep-ecopassport.org/site/wp-content/uploads/2026/06/PCR-4-ed4-EN-2021-09-06-PCR-edition-4.pdf
[ref-TfS]: https://www.carbon-transparency.org/news/tfs-and-pact-joint-guide
[ref-LSR]: https://ghgprotocol.org/blog/frequently-asked-questions-land-sector-and-removals-lsr-standard
[ref-GSA]: https://www.gsa.gov/cdnstatic/Low%20embodied%20carbon%20concrete%20SOW%20language-Sept%202022.pdf
[ref-Wire]: https://www.environdec.com/library/epd32747

