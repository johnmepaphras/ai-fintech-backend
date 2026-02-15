
# POs
# =============================
po_query_1 = """
Background:

A Purchase Order (PO) is created by the Purchase Team for the procurement of materials or services. Once the vendor is finalized and commercial terms, including pricing, are agreed upon, the Purchase Order is prepared, reviewed, and approved by the Purchase Team. Upon approval, the PO is released to the selected vendor.

The Purchase Order contains key details such as item description, quantity, rate, total amount, delivery date, delivery terms, and other relevant commercial conditions.

Observation:

As part of this review process, the rate mentioned in the released Purchase Order is compared with the prevailing market price of the respective item. If the market price is found to be significantly lower than the Purchase Order rate, the variance is highlighted and reported as an observation.

Give full details to the user with citations from the data.

"""

po_query_2 = """
"As part of this working, we verify the quantity of items ordered in the Purchase Order against the quantity of items actually received. If all items have not been received, the status of the Purchase Order remains Open in the system.

Further, we review whether any Purchase Order remains open and a subsequent Purchase Order for the same item has been raised at a higher price without complete receipt of items from the earlier Purchase Order. Such instances are highlighted as observations."
"""


# ACR
# =============================
acr_query_1 = """
"Background

The lease signing process consists of three documentation stages:

Term Sheet – Prepared during the deal discussion phase and approved internally by the Lessor.

EOI (Expression of Interest) – Issued to formally communicate the agreed commercial terms to the Lessee.

Lease Deed – Executed once the deal is finalized and ready for signing.

Upon signing of the EOI, the Finance Team creates a lease master in the ERP system for the purpose of invoice generation. At this stage, the lease status in the master is recorded as LOI/EOI. Once the Lease Deed is executed, the status in the lease master is updated to “Lease Deed.”

Observation:

As part of this working, we review the lease status reflected in the lease master. If the Lease Commencement Date (LCD) has passed while the status continues to remain LOI/EOI, it indicates that either the Lease Deed has not been executed or the lease status has not been updated by the Finance Team.

Further, as per legal requirements, Lease Deeds are required to be registered with the relevant authority within 120 days of execution. Accordingly, if more than 120 days have elapsed from the LCD and the lease status remains LOI/EOI, it indicates potential non-compliance with lease registration requirements, which is highlighted as an observation."

"""

acr_query_2 = """
"While creating the lease master in the ERP system, the security deposit amount is captured. The security deposit is calculated as a multiple of the monthly rental. As per the defined process, a minimum security deposit equivalent to six months’ rent is required to be collected.

As part of this working, we identify cases from the lease master where the security deposit is less than six months’ rental. For such cases, we verify whether the necessary approvals have been obtained in accordance with the Delegation of Authority (DOA) for acceptance of a lower security deposit. Any deviations without appropriate approvals are highlighted as observations."

"""

acr_query_3 = """
Once the lease master is created, the Finance Team generates and releases monthly invoices to the tenants. As part of this working, we verify whether the invoice amounts as per the Lease Master are accurately reflected in the invoice report. Any discrepancies between the Lease Master and the invoiced amounts are identified and highlighted as observations.

"""

sale_query_1 = """
"When sales are made on credit to customers, a credit limit is defined for each customer. As per the process, invoices should not be raised in the system once the outstanding balance exceeds the approved credit limit.

As part of this working, we review the customer ledger to determine the total outstanding balance after each invoice raised. If, at any point in time, the total due amount exceeds the approved credit limit, the instance is highlighted as an observation"

"""