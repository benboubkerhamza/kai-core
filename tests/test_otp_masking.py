"""Masquage des codes de vérification (ADR 0021, condition 4) : étroit par choix d'Hamza.

Deux risques testés : rater un code (moins grave : l'envoi reste verrouillé) et masquer à
tort un montant, un horaire ou un numéro (grave : les résumés deviendraient faux).
"""

import pytest

from kai.capabilities.mail.preprocess import OTP_MASK, mask_verification_codes


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Votre code de vérification : 482913", "482913"),
        ("Your verification code is 482 913.", "482 913"),
        ("Code OTP : 4829", "4829"),
        ("G-482913 est votre code de validation Google.", "G-482913"),
        ("Voici votre code de connexion :\n\n482913\n\nIl expire dans 10 minutes.", "482913"),
        ("Saisissez ce code de sécurité :\n482-913", "482-913"),
        ("Votre mot de passe à usage unique est 73920184", "73920184"),
        ("Use 551 204 as your Microsoft security code", "551 204"),
    ],
)
def test_codes_are_masked(text: str, secret: str) -> None:
    masked = mask_verification_codes(text)
    assert secret not in masked
    assert OTP_MASK in masked


@pytest.mark.parametrize(
    "text",
    [
        "Facture de 1250 € à valider avant vendredi",
        "Le code promo NOEL vous fait gagner 2000 € de réduction",
        "Code postal : 75011",
        "Point projet jeudi à 14h30 ?",
        "Commande 12345678 expédiée, suivi Colissimo",
        "Rappelle-moi au 06 12 34 56 78 pour le code de la porte",
        "Votre code client 834512 reste valable",
        "Le code de suivi 6A12345678901 est disponible",
        "Renouvellement le 15/12/2026, montant 2499 EUR",
        "Le rendez-vous de connexion est à 1430 heures",
    ],
)
def test_amounts_dates_and_identifiers_are_kept(text: str) -> None:
    assert mask_verification_codes(text) == text


def test_only_the_code_is_masked_not_the_rest_of_the_line() -> None:
    masked = mask_verification_codes("Votre code : 482913. Montant de la commande : 59 €.")
    assert masked == f"Votre code : {OTP_MASK}. Montant de la commande : 59 €."


def test_a_number_far_below_the_keyword_is_kept() -> None:
    text = "Votre code de connexion :\nBonjour\nMerci\n482913"
    assert mask_verification_codes(text) == text
