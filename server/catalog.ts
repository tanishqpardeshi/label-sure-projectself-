import type { FieldItem } from './engine.ts'

export const TILES: Array<[string, string, number, number]> = [
  ['JK', 'Jammu and Kashmir', 2, 1],
  ['LA', 'Ladakh', 3, 1],
  ['PB', 'Punjab', 2, 2],
  ['HP', 'Himachal Pradesh', 3, 2],
  ['CH', 'Chandigarh', 2, 3],
  ['UK', 'Uttarakhand', 4, 3],
  ['HR', 'Haryana', 3, 3],
  ['DL', 'Delhi', 3, 4],
  ['RJ', 'Rajasthan', 2, 4],
  ['UP', 'Uttar Pradesh', 4, 4],
  ['BR', 'Bihar', 5, 4],
  ['SK', 'Sikkim', 6, 3],
  ['AR', 'Arunachal Pradesh', 9, 3],
  ['AS', 'Assam', 8, 4],
  ['NL', 'Nagaland', 9, 4],
  ['MG', 'Meghalaya', 7, 4],
  ['MN', 'Manipur', 9, 5],
  ['TR', 'Tripura', 7, 5],
  ['MZ', 'Mizoram', 8, 5],
  ['WB', 'West Bengal', 6, 5],
  ['JH', 'Jharkhand', 5, 5],
  ['OD', 'Odisha', 5, 6],
  ['CG', 'Chhattisgarh', 4, 5],
  ['MP', 'Madhya Pradesh', 3, 5],
  ['GJ', 'Gujarat', 1, 5],
  ['DN', 'Dadra and Nagar Haveli and Daman and Diu', 1, 6],
  ['MH', 'Maharashtra', 2, 6],
  ['TG', 'Telangana', 3, 6],
  ['AP', 'Andhra Pradesh', 4, 7],
  ['GA', 'Goa', 2, 7],
  ['KA', 'Karnataka', 3, 7],
  ['KL', 'Kerala', 3, 8],
  ['TN', 'Tamil Nadu', 4, 8],
  ['PY', 'Puducherry', 5, 8],
  ['LD', 'Lakshadweep', 1, 8],
  ['AN', 'Andaman and Nicobar Islands', 7, 8],
]
export const REGIONS = TILES.map((t) => t[1]).sort()

export const DEFAULT_PERSPECTIVE: Record<string, string> = {
  manufacturer: 'Manufacturer',
  msme: 'MSME',
  consumer: 'Consumer',
  inspector: 'Legal Metrology Inspector',
  maintainer: 'Administrator',
}

export const VIEWS = [
  ...Object.values(DEFAULT_PERSPECTIVE),
  'Packer',
  'Importer',
  'E-commerce seller',
  'Grievance officer',
]

export const PACKAGES = ['Unknown', 'Retail', 'Wholesale', 'Industrial', 'Institutional']

const LM = 'https://consumeraffairs.gov.in/pages/legal-metrology-act'
const CP = 'https://consumeraffairs.gov.in/pages/consumer-protection-act'
const BIS = 'https://www.bis.gov.in/product-certification/products-under-compulsory-certification/?lang=en'
const FOOD = 'https://www.fssai.gov.in/cms/food-safety-and-standards-regulations.php'
const KERALA = 'https://lmd.kerala.gov.in/acts-and-rules/'

const SOURCES: Record<string, [string, string]> = {
  AC: ['FSSAI · Food Safety and Standards (Advertising and Claims) Regulations, 2018', FOOD],
  PC: ['Legal Metrology (Packaged Commodities) Rules, 2011', LM],
  LM: ['Legal Metrology Act, 2009', LM],
  GR: ['Legal Metrology (General) Rules, 2011', LM],
  CP: ['Consumer Protection Act, 2019', CP],
  EC: ['Consumer Protection (E-Commerce) Rules, 2020', CP],
  BIS: ['Bureau of Indian Standards Act, 2016', BIS],
  FS: ['FSSAI · Food Safety and Standards (Labelling and Display) Regulations, 2020', FOOD],
  ST: ['State enforcement · Legal Metrology Act, 2009', LM],
  KL: ['Kerala Legal Metrology (Enforcement) Rules, 2012', KERALA],
}

interface CatalogItem {
  id: string
  title: string
  clause: string
  description: string
  action: string
  scope?: string
  keys?: string
}

const ITEMS: CatalogItem[] = [
  { id: 'AC-01', title: 'Food claims and substantiation', clause: 'Regulation 4', description: 'Marketing claims on labels and advertisements need independent supporting evidence.', action: 'Record the exact wording and assess the supporting studies, conditions and qualifying statements.', scope: 'food' },
  { id: 'AC-02', title: 'Nutrition claims', clause: 'Regulation 5 and Schedule I', description: 'A descriptive nutrient claim can depend on a specific serving or reference amount.', action: 'Check the claim against the applicable nutrient conditions, units and laboratory records.', scope: 'food' },
  { id: 'AC-03', title: 'Health claims', clause: 'Regulation 6', description: 'Health claims depend on the exact substance, formulation and representation.', action: 'Check the authorised wording, conditions of use and scientific evidence for the advertised benefit.', scope: 'food' },
  { id: 'PC-01', title: 'Retail scope and exemptions', clause: 'Rules 2, 3 and 26', description: 'Classification depends on the buyer, intended use, pack and commodity.', action: 'Verify the supply contract, package size, exclusions and special product rules.' },
  { id: 'PC-02', title: 'Manufacturer and packer identity', clause: 'Rule 6(1)(a)', description: 'The responsible parties may differ from the brand owner.', action: 'Match each required name and address to the actual manufacturing and packing arrangement.', scope: 'retail', keys: 'manufacturer manufacturer_address packer packer_address' },
  { id: 'PC-03', title: 'Importer identification', clause: 'Rule 6(1)(a)', description: 'An imported retail pack calls for a review of the Indian importer details.', action: 'Reconcile the name and address with import records.', scope: 'retail imported', keys: 'importer importer_address' },
  { id: 'PC-04', title: 'Country of origin', clause: 'Rule 6(1)(aa)', description: "The origin declaration is separate from the importer's address.", action: 'Compare the stated country with manufacturing and customs records.', scope: 'retail imported', keys: 'origin' },
  { id: 'PC-05', title: 'Commodity name', clause: 'Rule 6(1)(b)', description: 'A brand alone may not identify the commodity.', action: 'Confirm the common or generic name and identify each component of a mixed pack.', scope: 'retail', keys: 'product_name' },
  { id: 'PC-06', title: 'Declared net contents', clause: 'Rule 6(1)(c) and Rule 13', description: 'The declared amount can refer to mass, volume, length or count.', action: 'Check the unit and printed amount separately from any physical measurement.', scope: 'retail', keys: 'net_quantity' },
  { id: 'PC-07', title: 'Date declaration', clause: 'Rule 6(1)(d)', description: 'The date event and exceptions depend on the product and operative amendment.', action: 'Identify the printed event and check the applicable date format and sector rules.', scope: 'retail', keys: 'manufacture_date packing_date import_date' },
  { id: 'PC-08', title: 'Maximum retail price', clause: 'Rule 6(1)(e) and Rule 18', description: 'The maximum retail price and an individual transaction price serve different purposes.', action: 'Check the rupee amount, tax-inclusive wording and actual receipt.', scope: 'retail', keys: 'mrp' },
  { id: 'PC-09', title: 'Dimensions where relevant', clause: 'Rule 6(1)(f)', description: 'Size may affect the selling price of the article.', action: 'Determine which dimensions matter and verify their units on the pack.', scope: 'retail' },
  { id: 'PC-10', title: 'Consumer care information', clause: 'Rule 6(2)', description: 'Contact declarations help identify the party handling complaints.', action: 'Read the full address and contact channels, then check the current required particulars.', scope: 'retail', keys: 'consumer_contact' },
  { id: 'PC-11', title: 'Online package information', clause: 'Rule 6(10)', description: 'Pre-sale display duties and exceptions differ from physical label requirements.', action: 'Compare the permitted listing with the pack and verify which declarations must appear online.', scope: 'retail online', keys: 'product_name mrp origin net_quantity' },
  { id: 'PC-12', title: 'Unit sale price', clause: 'Rule 6(11)', description: 'The reference unit, rounding and exceptions depend on the pack.', action: 'Check the applicable basis before comparing the printed rate with MRP divided by net contents.', scope: 'retail', keys: 'unit_price mrp net_quantity' },
  { id: 'PC-13', title: 'Display panel and readability', clause: 'Rules 7, 8 and 9', description: 'Placement, contrast, language and lettering need visual and dimensional review.', action: 'Inspect all panels and measure type on the physical pack using a suitable reference.', scope: 'retail' },
  { id: 'PC-14', title: 'Wholesale declarations', clause: 'Rule 24', description: 'A wholesale package has a separate declaration framework.', action: 'Review the outer pack, responsible party, commodity identity and contents or retail pack count.', scope: 'wholesale', keys: 'manufacturer packer importer product_name net_quantity' },
  { id: 'PC-15', title: 'Registration records', clause: 'Rule 27', description: 'A registration record cannot be authenticated from a printed name.', action: 'Check the relevant manufacturer, packer or importer registration with the competent authority.', keys: 'manufacturer packer importer' },
  { id: 'LM-01', title: 'Standard units', clause: 'Sections 4–8 and 11', description: 'Trade expressions and declarations may engage statutory units of measure.', action: 'Verify the quantity type, unit and symbol in the applicable schedule.', keys: 'net_quantity' },
  { id: 'LM-02', title: 'Pre-packaged commodity declarations', clause: 'Section 18', description: 'Scope depends on the transaction and the definition of a pre-packaged commodity.', action: 'Check the operative rules and advertising obligations before relying on the label.' },
  { id: 'LM-03', title: 'Instrument verification', clause: 'Section 24', description: 'Equipment used in transactions may require verification and stamping.', action: 'Inspect the instrument identifier, stamp and verification record. A package photo cannot establish actual quantity.' },
  { id: 'GR-01', title: 'Verification and re-verification', clause: 'Rule 27', description: 'The equipment class and use determine the verification procedure and period.', action: 'Check the applicable schedule, verification date and any repair or relocation history.' },
  { id: 'CP-01', title: 'Consumer information', clause: 'Section 2(9)(ii)', description: 'Consumers have an interest in accurate information about quantity, quality and price.', action: 'Compare the pack, ordering screen and receipt. Retain dated evidence.', keys: 'product_name net_quantity mrp' },
  { id: 'CP-02', title: 'Claims and representations', clause: 'Sections 2(28) and 2(47)', description: 'A misleading advertisement or unfair practice requires a factual assessment.', action: 'Collect the original claim, qualifications and supporting records for independent review.' },
  { id: 'CP-03', title: 'Complaint documentation', clause: 'Section 35', description: 'A formal consumer complaint is distinct from a private screening receipt.', action: 'Check standing, the proper forum and the current filing process before taking any action.' },
  { id: 'EC-01', title: 'Grievance contact and response', clause: 'Rule 4', description: "The platform's grievance arrangements need a separate review.", action: 'Check public contacts, acknowledgement and resolution timestamps against the applicable rule.', scope: 'online' },
  { id: 'EC-02', title: 'Marketplace disclosures', clause: 'Rule 5', description: 'A marketplace and its sellers have different responsibilities.', action: 'Record the seller identification, return terms and grievance tracking information visible before purchase.', scope: 'online' },
  { id: 'EC-03', title: 'Seller disclosures', clause: 'Rule 6(5)', description: 'Seller disclosures can include total price, mandatory information and origin.', action: 'Compare the live offer, charges and product particulars with the current amendment and physical pack.', scope: 'online', keys: 'origin product_name mrp' },
  { id: 'EC-04', title: 'Inventory-based sales', clause: 'Rule 7(1)', description: 'Inventory-based entities follow their own disclosure provisions.', action: 'Determine the platform model and inspect returns, warranty, expiry information and delivery terms.', scope: 'online' },
  { id: 'BIS-01', title: 'Compulsory certification coverage', clause: 'Section 16', description: 'Coverage turns on a specific product standard and an operative quality control order.', action: 'Find the exact product and model, order, commencement, exemptions and scheme in the BIS register.', keys: 'product_name' },
  { id: 'BIS-02', title: 'Standard Mark and licence', clause: 'Sections 13 and 17', description: 'A visible mark alone cannot establish the status of a licence or registration.', action: 'Confirm the scheme, number, manufacturing site, validity and permitted product scope with BIS.' },
  { id: 'FS-01', title: 'Name of food', clause: 'Regulation 5(1)', description: "The name should identify the food's true nature.", action: 'Compare the descriptive name with the product standard and formulation.', scope: 'food', keys: 'product_name' },
  { id: 'FS-02', title: 'Ingredients and additives', clause: 'Regulation 5(2) and 5(5)', description: 'Ingredient ordering and additive declarations have product-specific conditions.', action: 'Check the complete formula, ingredient order and additive identifiers.', scope: 'food', keys: 'ingredients' },
  { id: 'FS-03', title: 'Nutrition declaration', clause: 'Regulation 5(3)', description: 'Basis, portion and nutrient declarations require separate review.', action: 'Check the printed serving basis and applicable nutrient list against source calculations.', scope: 'food' },
  { id: 'FS-04', title: 'Vegetarian or non-vegetarian symbol', clause: 'Regulation 5(4)', description: 'A symbol requires inspection of shape, colour, size and placement.', action: 'Check the original artwork, formulation and applicable exceptions.', scope: 'food' },
  { id: 'FS-05', title: 'Food business operator details', clause: 'Regulation 5(6)', description: 'Brand owner and manufacturing roles may differ.', action: 'Match the declared parties and addresses with food business records.', scope: 'food', keys: 'manufacturer packer importer' },
  { id: 'FS-06', title: 'FSSAI logo and licence number', clause: 'Regulation 5(7)', description: 'Recognised text alone cannot authenticate a food licence.', action: "Check the logo and each applicable number against the authority's current licence record.", scope: 'food', keys: 'fssai' },
  { id: 'FS-07', title: 'Price, quantity and care declarations', clause: 'Regulation 5(8)', description: 'Food labels also engage relevant Legal Metrology requirements.', action: 'Review the cross-referenced provisions and any product-specific exception.', scope: 'food', keys: 'net_quantity mrp consumer_contact' },
  { id: 'FS-08', title: 'Batch identification', clause: 'Regulation 5(9)', description: 'Lot, code or batch data supports traceability.', action: 'Reconcile the code with the production record.', scope: 'food', keys: 'batch' },
  { id: 'FS-09', title: 'Date marking', clause: 'Regulation 5(10)', description: 'Use-by, expiry and best-before dates serve different purposes.', action: 'Verify date type, format, shelf life and storage conditions against the product specification.', scope: 'food', keys: 'manufacture_date packing_date use_by best_before' },
  { id: 'FS-10', title: 'Imported food origin', clause: 'Regulation 5(11)', description: 'Imported food requires a separate origin review.', action: 'Match the country declaration to the import documentation.', scope: 'food imported', keys: 'origin' },
  { id: 'FS-11', title: 'Directions for use', clause: 'Regulation 5(12)', description: 'Preparation or storage instructions may affect safe use.', action: 'Review the full instructions and preparation conditions for this food.', scope: 'food' },
  { id: 'FS-12', title: 'Allergen declaration', clause: 'Regulation 5(13)', description: 'Ingredients alone may not capture all allergen information.', action: 'Compare the separate declaration, ingredients and manufacturing cross-contact assessment.', scope: 'food', keys: 'ingredients' },
  { id: 'ST-01', title: 'Competent state authority', clause: 'Sections 14 and 53', description: 'State officers and local enforcement procedures depend on jurisdiction.', action: 'Identify the Controller and consult the current state gazette, local verification procedure and forms.', scope: 'state' },
  { id: 'KL-01', title: 'Kerala enforcement procedure', clause: 'State enforcement rules and schedules', description: 'Kerala publishes a separate enforcement rules index.', action: "Consult Kerala's Controller for the current instrument category, verification procedure and applicable schedule.", scope: 'kerala' },
]

const ROLE_NOTES: Record<string, string> = {
  Manufacturer: 'Compare the print proof with production records.',
  MSME: 'Record any applicable exemption and its source before printing.',
  Consumer: 'Keep the package photographs and receipt private.',
  'Legal Metrology Inspector': 'Document the evidence and review the current provision before escalation.',
  Administrator: 'Record the source edition and reviewer before approving any change.',
  Importer: 'Compare with the consignment records.',
  Packer: 'Compare with the packing run and approved artwork.',
  'E-commerce seller': 'Keep a dated copy of the offer.',
  'Grievance officer': 'Preserve the receipt and separate allegations from verified facts.',
}

const FOCUS_ORDER: Record<string, string[]> = {
  Manufacturer: 'PC-02 PC-05 PC-06 PC-07 PC-08 PC-13 PC-15'.split(' '),
  MSME: 'PC-01 PC-15 PC-02 PC-06 PC-08 PC-10'.split(' '),
  Consumer: 'PC-08 PC-10 CP-01 CP-03 EC-01 PC-06'.split(' '),
  'Legal Metrology Inspector': 'PC-01 PC-13 PC-14 LM-03 GR-01 ST-01'.split(' '),
  Administrator: 'ST-01 PC-01 CP-03 BIS-01 GR-01'.split(' '),
  Importer: 'PC-03 PC-04 PC-15 FS-10'.split(' '),
  Packer: 'PC-02 PC-06 PC-07 PC-13 PC-15'.split(' '),
  'E-commerce seller': 'PC-11 EC-03 EC-02 EC-01'.split(' '),
  'Grievance officer': 'EC-01 CP-03 CP-02 PC-10 ST-01'.split(' '),
}

export function guide(context: Record<string, unknown>, fields?: FieldItem[]) {
  const pkg = String(context.package ?? '')
  const category = String(context.category ?? '')
  const region = String(context.region ?? '')
  const origin = String(context.origin ?? '')
  const facts: Record<string, boolean | null> = {
    retail: pkg === 'Retail' ? true : pkg === 'Wholesale' ? false : null,
    wholesale: pkg === 'Wholesale' ? true : pkg === 'Retail' ? false : null,
    imported: origin === 'imported' ? true : origin === 'domestic' ? false : null,
    food:
      !category || category === 'Unknown' || category === 'Other'
        ? null
        : category === 'Food' || category === 'Beverages',
    online: typeof context.online === 'boolean' ? context.online : null,
    state: region ? true : null,
    kerala: region ? region === 'Kerala' : null,
  }
  const order = FOCUS_ORDER[String(context.perspective ?? '')] ?? []

  const rows = ITEMS.map((item) => {
    const [framework, url] = SOURCES[item.id.split('-')[0]]
    const scope = (item.scope ?? '').split(/\s+/).filter(Boolean)
    const missing = scope.filter((s) => facts[s] === null)
    const excluded = scope.filter((s) => facts[s] === false)
    const keys = (item.keys ?? '').split(/\s+/).filter(Boolean)
    const candidates = (fields ?? []).filter((f) => keys.includes(f.key))
    let refs: string[] = []
    for (const f of candidates) {
      for (const rid of f.region_ids ?? []) {
        if (!refs.includes(rid)) refs.push(rid)
      }
    }
    let reason = 'Confirm scope and the applicable amendments.'
    let status = 'Manual review'
    if (excluded.length > 0) {
      status = 'Excluded'
      reason = `Outside the selected context. Review requires ${excluded.join(', ')} scope.`
      refs = []
    } else if (missing.length > 0) {
      status = 'Context needed'
      reason = `Confirm applicability for ${missing.join(', ')}.`
    } else if (!fields) {
      status = 'Reference only'
    } else if (keys.length > 0) {
      if (candidates.length === 0 || refs.length === 0) {
        status = 'Evidence needed'
        reason = 'No linked reading in these panels. Check the complete package.'
      } else if (
        candidates.some(
          (f) =>
            f.issue ||
            !f.value ||
            (f.source !== 'reviewer' && (f.confidence === null || f.confidence < 0.85 || f.confidence > 1)),
        )
      ) {
        status = 'Review reading'
        reason = 'Inspect unclear or conflicting readings against the original.'
      } else {
        status = 'Evidence linked'
        reason = 'Relevant readings only. Check all particulars and exceptions manually.'
      }
    }
    if (context.exception) reason += ' Verify the stated exception independently.'
    if (item.id.startsWith('ST-') && region) reason += ` Selected region is ${region}.`
    if (context.date) reason += ` Check the text in force on ${String(context.date)}.`
    const roleNote = ROLE_NOTES[String(context.perspective ?? '')] ?? ''
    const action = [item.action, roleNote].filter(Boolean).join(' ')
    const focus = order.includes(item.id) && status !== 'Excluded'
    return {
      id: item.id,
      title: item.title,
      framework,
      clause: item.clause,
      url,
      description: item.description,
      action,
      status,
      reason,
      field_keys: keys,
      region_ids: refs,
      focus,
    }
  })

  return rows.sort((a, b) => {
    const ai = a.focus ? order.indexOf(a.id) : order.length
    const bi = b.focus ? order.indexOf(b.id) : order.length
    return ai - bi
  })
}
