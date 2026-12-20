"""Draft research prompts. This module never imports the screening engine."""

from __future__ import annotations

from dataclasses import dataclass

LM = "https://consumeraffairs.gov.in/pages/legal-metrology-act"
CP = "https://consumeraffairs.gov.in/pages/consumer-protection-act"
BIS = "https://www.bis.gov.in/product-certification/products-under-compulsory-certification/?lang=en"
FOOD = "https://www.fssai.gov.in/cms/food-safety-and-standards-regulations.php"
KERALA = "https://lmd.kerala.gov.in/acts-and-rules/"
SOURCES = {
    "AC": (
        "FSSAI · Food Safety and Standards (Advertising and Claims) Regulations, 2018",
        FOOD,
    ),
    "PC": ("Legal Metrology (Packaged Commodities) Rules, 2011", LM),
    "LM": ("Legal Metrology Act, 2009", LM),
    "GR": ("Legal Metrology (General) Rules, 2011", LM),
    "CP": ("Consumer Protection Act, 2019", CP),
    "EC": ("Consumer Protection (E-Commerce) Rules, 2020", CP),
    "BIS": ("Bureau of Indian Standards Act, 2016", BIS),
    "FS": (
        "FSSAI · Food Safety and Standards (Labelling and Display) Regulations, 2020",
        FOOD,
    ),
    "ST": ("State enforcement · Legal Metrology Act, 2009", LM),
    "KL": ("Kerala Legal Metrology (Enforcement) Rules, 2012", KERALA),
}


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    clause: str
    description: str
    action: str
    scope: str = ""
    keys: str = ""


ITEMS = (
    Item(
        "AC-01",
        "Food claims and substantiation",
        "Regulation 4",
        "Marketing claims on labels and advertisements need independent supporting evidence.",
        "Record the exact wording and assess the supporting studies, conditions and qualifying statements.",
        "food",
    ),
    Item(
        "AC-02",
        "Nutrition claims",
        "Regulation 5 and Schedule I",
        "A descriptive nutrient claim can depend on a specific serving or reference amount.",
        "Check the claim against the applicable nutrient conditions, units and laboratory records.",
        "food",
    ),
    Item(
        "AC-03",
        "Health claims",
        "Regulation 6",
        "Health claims depend on the exact substance, formulation and representation.",
        "Check the authorised wording, conditions of use and scientific evidence for the advertised benefit.",
        "food",
    ),
    Item(
        "PC-01",
        "Retail scope and exemptions",
        "Rules 2, 3 and 26",
        "Classification depends on the buyer, intended use, pack and commodity.",
        "Verify the supply contract, package size, exclusions and special product rules.",
    ),
    Item(
        "PC-02",
        "Manufacturer and packer identity",
        "Rule 6(1)(a)",
        "The responsible parties may differ from the brand owner.",
        "Match each required name and address to the actual manufacturing and packing arrangement.",
        "retail",
        "manufacturer manufacturer_address packer packer_address",
    ),
    Item(
        "PC-03",
        "Importer identification",
        "Rule 6(1)(a)",
        "An imported retail pack calls for a review of the Indian importer details.",
        "Reconcile the name and address with import records.",
        "retail imported",
        "importer importer_address",
    ),
    Item(
        "PC-04",
        "Country of origin",
        "Rule 6(1)(aa)",
        "The origin declaration is separate from the importer's address.",
        "Compare the stated country with manufacturing and customs records.",
        "retail imported",
        "origin",
    ),
    Item(
        "PC-05",
        "Commodity name",
        "Rule 6(1)(b)",
        "A brand alone may not identify the commodity.",
        "Confirm the common or generic name and identify each component of a mixed pack.",
        "retail",
        "product_name",
    ),
    Item(
        "PC-06",
        "Declared net contents",
        "Rule 6(1)(c) and Rule 13",
        "The declared amount can refer to mass, volume, length or count.",
        "Check the unit and printed amount separately from any physical measurement.",
        "retail",
        "net_quantity",
    ),
    Item(
        "PC-07",
        "Date declaration",
        "Rule 6(1)(d)",
        "The date event and exceptions depend on the product and operative amendment.",
        "Identify the printed event and check the applicable date format and sector rules.",
        "retail",
        "manufacture_date packing_date import_date",
    ),
    Item(
        "PC-08",
        "Maximum retail price",
        "Rule 6(1)(e) and Rule 18",
        "The maximum retail price and an individual transaction price serve different purposes.",
        "Check the rupee amount, tax-inclusive wording and actual receipt.",
        "retail",
        "mrp",
    ),
    Item(
        "PC-09",
        "Dimensions where relevant",
        "Rule 6(1)(f)",
        "Size may affect the selling price of the article.",
        "Determine which dimensions matter and verify their units on the pack.",
        "retail",
    ),
    Item(
        "PC-10",
        "Consumer care information",
        "Rule 6(2)",
        "Contact declarations help identify the party handling complaints.",
        "Read the full address and contact channels, then check the current required particulars.",
        "retail",
        "consumer_contact",
    ),
    Item(
        "PC-11",
        "Online package information",
        "Rule 6(10)",
        "Pre-sale display duties and exceptions differ from physical label requirements.",
        "Compare the permitted listing with the pack and verify which declarations must appear online.",
        "retail online",
        "product_name mrp origin net_quantity",
    ),
    Item(
        "PC-12",
        "Unit sale price",
        "Rule 6(11)",
        "The reference unit, rounding and exceptions depend on the pack.",
        "Check the applicable basis before comparing the printed rate with MRP divided by net contents.",
        "retail",
        "unit_price mrp net_quantity",
    ),
    Item(
        "PC-13",
        "Display panel and readability",
        "Rules 7, 8 and 9",
        "Placement, contrast, language and lettering need visual and dimensional review.",
        "Inspect all panels and measure type on the physical pack using a suitable reference.",
        "retail",
    ),
    Item(
        "PC-14",
        "Wholesale declarations",
        "Rule 24",
        "A wholesale package has a separate declaration framework.",
        "Review the outer pack, responsible party, commodity identity and contents or retail pack count.",
        "wholesale",
        "manufacturer packer importer product_name net_quantity",
    ),
    Item(
        "PC-15",
        "Registration records",
        "Rule 27",
        "A registration record cannot be authenticated from a printed name.",
        "Check the relevant manufacturer, packer or importer registration with the competent authority.",
        keys="manufacturer packer importer",
    ),
    Item(
        "LM-01",
        "Standard units",
        "Sections 4–8 and 11",
        "Trade expressions and declarations may engage statutory units of measure.",
        "Verify the quantity type, unit and symbol in the applicable schedule.",
        keys="net_quantity",
    ),
    Item(
        "LM-02",
        "Pre-packaged commodity declarations",
        "Section 18",
        "Scope depends on the transaction and the definition of a pre-packaged commodity.",
        "Check the operative rules and advertising obligations before relying on the label.",
    ),
    Item(
        "LM-03",
        "Instrument verification",
        "Section 24",
        "Equipment used in transactions may require verification and stamping.",
        "Inspect the instrument identifier, stamp and verification record. A package photo cannot establish actual quantity.",
    ),
    Item(
        "GR-01",
        "Verification and re-verification",
        "Rule 27",
        "The equipment class and use determine the verification procedure and period.",
        "Check the applicable schedule, verification date and any repair or relocation history.",
    ),
    Item(
        "CP-01",
        "Consumer information",
        "Section 2(9)(ii)",
        "Consumers have an interest in accurate information about quantity, quality and price.",
        "Compare the pack, ordering screen and receipt. Retain dated evidence.",
        keys="product_name net_quantity mrp",
    ),
    Item(
        "CP-02",
        "Claims and representations",
        "Sections 2(28) and 2(47)",
        "A misleading advertisement or unfair practice requires a factual assessment.",
        "Collect the original claim, qualifications and supporting records for independent review.",
    ),
    Item(
        "CP-03",
        "Complaint documentation",
        "Section 35",
        "A formal consumer complaint is distinct from a private screening receipt.",
        "Check standing, the proper forum and the current filing process before taking any action.",
    ),
    Item(
        "EC-01",
        "Grievance contact and response",
        "Rule 4",
        "The platform's grievance arrangements need a separate review.",
        "Check public contacts, acknowledgement and resolution timestamps against the applicable rule.",
        "online",
    ),
    Item(
        "EC-02",
        "Marketplace disclosures",
        "Rule 5",
        "A marketplace and its sellers have different responsibilities.",
        "Record the seller identification, return terms and grievance tracking information visible before purchase.",
        "online",
    ),
    Item(
        "EC-03",
        "Seller disclosures",
        "Rule 6(5)",
        "Seller disclosures can include total price, mandatory information and origin.",
        "Compare the live offer, charges and product particulars with the current amendment and physical pack.",
        "online",
        "origin product_name mrp",
    ),
    Item(
        "EC-04",
        "Inventory-based sales",
        "Rule 7(1)",
        "Inventory-based entities follow their own disclosure provisions.",
        "Determine the platform model and inspect returns, warranty, expiry information and delivery terms.",
        "online",
    ),
    Item(
        "BIS-01",
        "Compulsory certification coverage",
        "Section 16",
        "Coverage turns on a specific product standard and an operative quality control order.",
        "Find the exact product and model, order, commencement, exemptions and scheme in the BIS register.",
        keys="product_name",
    ),
    Item(
        "BIS-02",
        "Standard Mark and licence",
        "Sections 13 and 17",
        "A visible mark alone cannot establish the status of a licence or registration.",
        "Confirm the scheme, number, manufacturing site, validity and permitted product scope with BIS.",
    ),
    Item(
        "FS-01",
        "Name of food",
        "Regulation 5(1)",
        "The name should identify the food's true nature.",
        "Compare the descriptive name with the product standard and formulation.",
        "food",
        "product_name",
    ),
    Item(
        "FS-02",
        "Ingredients and additives",
        "Regulation 5(2) and 5(5)",
        "Ingredient ordering and additive declarations have product-specific conditions.",
        "Check the complete formula, ingredient order and additive identifiers.",
        "food",
        "ingredients",
    ),
    Item(
        "FS-03",
        "Nutrition declaration",
        "Regulation 5(3)",
        "Basis, portion and nutrient declarations require separate review.",
        "Check the printed serving basis and applicable nutrient list against source calculations.",
        "food",
    ),
    Item(
        "FS-04",
        "Vegetarian or non-vegetarian symbol",
        "Regulation 5(4)",
        "A symbol requires inspection of shape, colour, size and placement.",
        "Check the original artwork, formulation and applicable exceptions.",
        "food",
    ),
    Item(
        "FS-05",
        "Food business operator details",
        "Regulation 5(6)",
        "Brand owner and manufacturing roles may differ.",
        "Match the declared parties and addresses with food business records.",
        "food",
        "manufacturer packer importer",
    ),
    Item(
        "FS-06",
        "FSSAI logo and licence number",
        "Regulation 5(7)",
        "Recognised text alone cannot authenticate a food licence.",
        "Check the logo and each applicable number against the authority's current licence record.",
        "food",
        "fssai",
    ),
    Item(
        "FS-07",
        "Price, quantity and care declarations",
        "Regulation 5(8)",
        "Food labels also engage relevant Legal Metrology requirements.",
        "Review the cross-referenced provisions and any product-specific exception.",
        "food",
        "net_quantity mrp consumer_contact",
    ),
    Item(
        "FS-08",
        "Batch identification",
        "Regulation 5(9)",
        "Lot, code or batch data supports traceability.",
        "Reconcile the code with the production record.",
        "food",
        "batch",
    ),
    Item(
        "FS-09",
        "Date marking",
        "Regulation 5(10)",
        "Use-by, expiry and best-before dates serve different purposes.",
        "Verify date type, format, shelf life and storage conditions against the product specification.",
        "food",
        "manufacture_date packing_date use_by best_before",
    ),
    Item(
        "FS-10",
        "Imported food origin",
        "Regulation 5(11)",
        "Imported food requires a separate origin review.",
        "Match the country declaration to the import documentation.",
        "food imported",
        "origin",
    ),
    Item(
        "FS-11",
        "Directions for use",
        "Regulation 5(12)",
        "Preparation or storage instructions may affect safe use.",
        "Review the full instructions and preparation conditions for this food.",
        "food",
    ),
    Item(
        "FS-12",
        "Allergen declaration",
        "Regulation 5(13)",
        "Ingredients alone may not capture all allergen information.",
        "Compare the separate declaration, ingredients and manufacturing cross-contact assessment.",
        "food",
        "ingredients",
    ),
    Item(
        "ST-01",
        "Competent state authority",
        "Sections 14 and 53",
        "State officers and local enforcement procedures depend on jurisdiction.",
        "Identify the Controller and consult the current state gazette, local verification procedure and forms.",
        "state",
    ),
    Item(
        "KL-01",
        "Kerala enforcement procedure",
        "State enforcement rules and schedules",
        "Kerala publishes a separate enforcement rules index.",
        "Consult Kerala's Controller for the current instrument category, verification procedure and applicable schedule.",
        "kerala",
    ),
)

ROLES = {
    "Manufacturer": "Compare the print proof with production records.",
    "MSME": "Record any applicable exemption and its source before printing.",
    "Consumer": "Keep the package photographs and receipt private.",
    "Legal Metrology Inspector": "Document the evidence and review the current provision before escalation.",
    "Administrator": "Record the source edition and reviewer before approving any change.",
    "Importer": "Compare with the consignment records.",
    "Packer": "Compare with the packing run and approved artwork.",
    "E-commerce seller": "Keep a dated copy of the offer.",
    "Grievance officer": "Preserve the receipt and separate allegations from verified facts.",
}


def checklist(context: dict, fields: list | None = None) -> list[dict]:
    package = context.get("package")
    category = context.get("category")
    region = context.get("region")
    origin = context.get("origin")
    facts = {
        "retail": None
        if package not in {"Retail", "Wholesale"}
        else package == "Retail",
        "wholesale": None
        if package not in {"Retail", "Wholesale"}
        else package == "Wholesale",
        "imported": None
        if origin not in {"domestic", "imported"}
        else origin == "imported",
        "food": None
        if category in {None, "", "Unknown", "Other"}
        else category in {"Food", "Beverages"},
        "online": context.get("online"),
        "state": True if region else None,
        "kerala": region == "Kerala" if region else None,
    }
    rows = []
    for item in ITEMS:
        framework, url = SOURCES[item.id.split("-")[0]]
        scope = item.scope.split()
        missing = [s for s in scope if facts[s] is None]
        excluded = [s for s in scope if facts[s] is False]
        keys = item.keys.split()
        candidates = [f for f in fields or [] if f.get("key") in keys]
        refs = list(
            dict.fromkeys(r for f in candidates for r in f.get("region_ids", []))
        )
        reason = "Confirm scope and the applicable amendments."
        status = "Manual review"
        if excluded:
            status = "Excluded"
            reason = (
                "Outside the selected context. Review requires "
                + ", ".join(excluded)
                + " scope."
            )
            refs = []
        elif missing:
            status = "Context needed"
            reason = "Confirm applicability for " + ", ".join(missing) + "."
        elif fields is None:
            status = "Reference only"
        elif keys:
            if not candidates or not refs:
                status = "Evidence needed"
                reason = (
                    "No linked reading in these panels. Check the complete package."
                )
            elif any(
                f.get("issue")
                or not f.get("value")
                or (
                    f.get("source") != "reviewer"
                    and (
                        f.get("confidence") is None or not 0.85 <= f["confidence"] <= 1
                    )
                )
                for f in candidates
            ):
                status = "Review reading"
                reason = "Inspect unclear or conflicting readings against the original."
            else:
                status = "Evidence linked"
                reason = "Relevant readings only. Check all particulars and exceptions manually."
        if context.get("exception"):
            reason += " Verify the stated exception independently."
        if item.id.startswith("ST-") and region:
            reason += f" Selected region is {region}."
        if context.get("date"):
            reason += f" Check the text in force on {context['date']}."
        action = " ".join(
            (item.action, ROLES.get(context.get("perspective"), ""))
        ).strip()
        rows.append(
            dict(
                id=item.id,
                title=item.title,
                framework=framework,
                clause=item.clause,
                url=url,
                description=item.description,
                action=action,
                status=status,
                reason=reason,
                region_ids=refs,
            )
        )
    return rows
