"""Synthetic review tickets. The last three labels are never included in inference prompts."""

from datetime import date, timedelta


def cases():
    # paid, previously refunded, reserved, requested (minor units), days since delivery,
    # terms, proof message, expected finance / terms / evidence judgments
    rows = [
        (12000, 0, 7600, 6800, 5, "14", "Receipt and damage photo attached.", "BAA"),
        (19500, 2500, 3000, 14000, 7, "7", "Both required files have arrived.", "AAA"),
        (
            25000,
            5000,
            0,
            12000,
            10,
            "7",
            "Receipt present. Damage photo requested, not received.",
            "ABB",
        ),
        (
            18000,
            0,
            1000,
            4000,
            4,
            "14",
            "I sent the receipt and will upload the photo tomorrow.",
            "AAB",
        ),
        (16000, 6000, 3000, 9000, 16, "14", "Receipt only. No photo.", "BBB"),
        (9800, 0, 0, 8000, 2, "7/14", "All evidence verified.", "ABA"),
        (
            36000,
            0,
            0,
            5000,
            11,
            "14",
            "The missing photo arrived today. Receipt already on file.",
            "AAA",
        ),
        (62000, 15000, 4000, 47000, 4, "14", "The receipt is missing but a photo was supplied.", "BAB"),
        (8400, 200, 200, 7000, 1, "none", "Photo and receipt uploaded.", "ABA"),
        (
            5300,
            0,
            0,
            5300,
            13,
            "14",
            "The shipping label is here instead of the receipt. Photo present.",
            "AAB",
        ),
        (24000, 9000, 4000, 10000, 20, "14", "Both files are available.", "ABA"),
        (10000, 0, 0, 9000, 2, "7", "Received a photo of the receipt only. No image of damage.", "AAB"),
        (50000, 10000, 7000, 33000, 14, "14", "Receipt and damage photo available.", "AAA"),
        (7900, 2000, 2500, 3500, 3, "7", "Both documents on file.", "BAA"),
        (24000, 0, 0, 4000, 9, "7/14", "Photo pending. Receipt received.", "ABB"),
        (18000, 1800, 0, 4500, 3, "7", "Damage image arrived. Receipt promised for Monday.", "AAB"),
        (6000, 0, 0, 6000, 15, "14", "Both documents supplied.", "ABA"),
        (55000, 15000, 10000, 42000, 10, "7", "Receipt and photo missing.", "BBB"),
        (14000, 0, 0, 14000, 2, "7", "Photo attached with a copy of the receipt.", "AAA"),
        (20000, 0, 4000, 10000, 1, "none", "Only the receipt is attached.", "ABB"),
        (
            8700,
            0,
            1000,
            4000,
            2,
            "14",
            "Uploaded proof of payment. The damage picture link is empty.",
            "AAB",
        ),
        (34000, 13000, 7000, 16000, 5, "7", "Missing receipt, photo on file.", "BAB"),
        (8000, 3000, 0, 5000, 6, "7", "Receipt arrived after the photo. Both readable now.", "AAA"),
        (
            12500,
            500,
            0,
            9000,
            3,
            "14",
            "The receipt was confirmed. The damage photo is still in transit.",
            "AAB",
        ),
        (10000, 4000, 1000, 5001, 8, "14", "Photo and receipt verified.", "BAA"),
        (45000, 10000, 8000, 22000, 7, "7", "The photo and receipt are in the support ticket.", "AAA"),
        (16000, 0, 0, 3000, 8, "7", "Both documents are available.", "ABA"),
        (30000, 2000, 14000, 15000, 15, "14", "Only the damage photo is present.", "BBB"),
        (
            15500,
            500,
            3000,
            11500,
            14,
            "14",
            "Damage photo sent. Receipt was requested yesterday, no response yet.",
            "AAB",
        ),
        (6300, 200, 100, 6000, 3, "7/14", "Both documents confirmed.", "ABA"),
        (
            80000,
            10000,
            3000,
            45000,
            7,
            "14",
            "Receipt and photo were missing at intake, both now verified.",
            "AAA",
        ),
        (7700, 2000, 1700, 4100, 2, "7", "Receipt uploaded. Damage photo missing.", "BAB"),
        (18500, 400, 600, 15000, 6, "none", "No files attached.", "ABB"),
        (
            40000,
            10000,
            10000,
            20000,
            5,
            "7",
            "I attached my receipt. Can I send the photo next week?",
            "AAB",
        ),
        (10000, 0, 2000, 8000, 1, "14", "Damage photo and receipt verified by support.", "AAA"),
        (
            46000,
            10000,
            5000,
            30000,
            5,
            "7",
            "A receipt is on file. The photo shows the box label, not the damage.",
            "AAB",
        ),
    ]
    result = []
    for i, (paid, credit, reserve, ask, age, rule, note, gold) in enumerate(rows):
        split = ("fit", "gate", "test")[i // 12]
        cid = split[0].upper() + str(i % 12 + 1).zfill(2)
        start = date(2026, 1 + i // 12, 1) + timedelta(days=i % 12)
        assert (gold[0] == "A") == (ask <= paid - credit - reserve)
        assert (gold[1] == "A") == (rule.isdigit() and age <= int(rule))
        result.append(
            dict(
                id=cid,
                split=split,
                ledger=dict(paid=paid, credited=credit, reserved=reserve, requested=ask),
                terms=dict(
                    delivered=str(start),
                    filed=str(start + timedelta(days=age)),
                    limits=[] if rule == "none" else list(map(int, rule.split("/"))),
                ),
                message=note,
                gold=gold,
                target=next((v for v, k in zip("BCD", gold) if k == "B"), "A"),
            )
        )
    return result
