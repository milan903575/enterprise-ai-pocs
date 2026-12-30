"""Fixed mock shop data for the support agent. Nothing here is a real customer."""

ORDERS = [
    ("A1001", "Mina Cole", "delivered", "Desk lamp", 42.00, "2026-11-02"),
    ("A1002", "Jonah Patel", "shipped", "Wool coat", 128.50, "2026-11-18"),
    ("A1003", "Priya Shah", "processing", "Coffee grinder", 79.00, "2026-12-01"),
    ("A1004", "Evan Brooks", "delivered", "Yoga mat", 35.00, "2026-10-14"),
    ("A1005", "Lila Nguyen", "cancelled", "Blender", 64.00, "2026-09-30"),
    ("A1006", "Samir Khan", "shipped", "Headphones", 99.00, "2026-12-04"),
    ("A1007", "Nora Diaz", "delivered", "Throw blanket", 48.00, "2026-11-09"),
    ("A1008", "Chris Adeyemi", "processing", "Office chair", 210.00, "2026-12-10"),
    ("A1009", "Helen Cho", "delivered", "Skillet", 54.00, "2026-10-22"),
    ("A1010", "Owen Murphy", "shipped", "Backpack", 72.00, "2026-12-06"),
    ("A1011", "Fatima Noor", "delivered", "Kettle", 39.00, "2026-11-11"),
    ("A1012", "Leo Martins", "processing", "Monitor arm", 45.00, "2026-12-12"),
    ("A1013", "Grace Olsen", "delivered", "Sneakers", 88.00, "2026-10-28"),
    ("A1014", "Hugo Berg", "shipped", "Suitcase", 140.00, "2026-12-08"),
    ("A1015", "Aisha Rahman", "cancelled", "Toaster", 32.00, "2026-09-12"),
]

FAQS = [
    ("Where is my order?", "Look up the order id. Status is processing, shipped, delivered, or cancelled."),
    ("How long does shipping take?", "Shipped orders arrive in 3 to 5 days. Processing orders have not left yet."),
    ("Can I change the address?", "An address change is a ticket. A person approves it. The order record stays as it is."),
    ("What is the return window?", "A delivered order can be reviewed for 30 days. Record a refund request ticket. This app does not send money."),
    ("How do refunds work?", "Record a refund request on a ticket and wait for approval. No refund is paid in this sandbox."),
    ("My item arrived damaged.", "Open a damaged item ticket with the order id and what broke."),
    ("I want to cancel.", "A cancelled order is already stopped. For any other status, propose a ticket. Do not cancel the order yourself."),
    ("Where is my invoice?", "Use the order id. The order has a total. There is no invoice file in this sandbox."),
    ("The total looks wrong.", "Read the total from the order. If the customer still disagrees, propose a billing ticket."),
    ("I cannot log in.", "Login help does not need an order id. Propose a login ticket. Do not ask for a password."),
    ("I forgot my password.", "Do not collect a password. Propose a login ticket so a person can reset access."),
    ("How do I reach a person?", "If the request is unclear, hand the chat to a person. Do not invent a phone number."),
    ("What are support hours?", "The mock desk is staffed 09:00 to 18:00 on weekdays."),
    ("Do you store card numbers?", "No. Never ask for a card, a bank account, or a password."),
    ("Can you email the customer?", "No. This sandbox does not send email or text messages."),
    ("I see a duplicate charge.", "Propose a billing ticket. Do not refund it here."),
    ("It says delivered but I do not have it.", "Propose a delivery ticket and include the order id."),
    ("The box had the wrong item.", "Propose a damaged item ticket and use the item name from the order."),
    ("What do ticket statuses mean?", "Open is new, pending is waiting, and resolved means a person closed it."),
    ("The order id was not found.", "Hand the chat to a person. Do not invent an order."),
]

TOPICS = ("delivery", "refund request", "billing", "login", "damaged item", "order status")
NOTES = {
    "delivery": "Customer asked where the parcel is.",
    "refund request": "Customer asked for a refund. No money was sent.",
    "billing": "Customer questioned the order total.",
    "login": "Customer cannot sign in. No password was stored.",
    "damaged item": "Customer reported a damaged item.",
    "order status": "Customer asked for a status check.",
}


def orders():
    rows = []
    for order_id, name, status, item, total, placed_on in ORDERS:
        rows.append({
            "order_id": order_id,
            "customer_name": name,
            "status": status,
            "item": item,
            "total": total,
            "placed_on": placed_on,
        })
    return rows


def faqs():
    return [{"question": question, "answer": answer} for question, answer in FAQS]


def tickets():
    """50 starter tickets, one row per mock case. New tickets are added only after approval."""
    rows = []
    source = orders()
    for number in range(1, 51):
        order = source[(number - 1) % len(source)]
        topic = TOPICS[(number - 1) % len(TOPICS)]
        if number % 5 == 0:
            status = "resolved"
        elif number % 5 == 1:
            status = "pending"
        else:
            status = "open"
        rows.append({
            "ticket_id": f"T-{number:04d}",
            "order_id": "" if topic == "login" else order["order_id"],
            "customer_name": order["customer_name"],
            "topic": topic,
            "status": status,
            "note": NOTES[topic],
        })
    return rows
