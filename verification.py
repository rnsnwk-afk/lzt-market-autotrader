"""Консервативная проверка права на перепродажу."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Verification:
    valid: bool
    resale_authorized: bool
    reason: str


def verify_dry_run(lot):
    if lot.resale_allowed and lot.features:
        return Verification(True,True,'simulated_public_facts')
    return Verification(False,False,'rights_unconfirmed')


def verify_live(check_response, owned_response=None):
    # Verified against a real one-cent transaction: check-account returns
    # status='ok' with item_state='paid'; GET /{item_id} then reports
    # canResellItem. Keep explicit flags for forward-compatible responses.
    if not isinstance(check_response,dict):
        return Verification(False,False,'manual_verification_required')
    check_item=check_response.get('item',check_response)
    owned_item=(owned_response.get('item',owned_response)
                if isinstance(owned_response,dict) else {})
    valid = ((check_response.get('status')=='ok' and isinstance(check_item,dict)
              and check_item.get('item_state')=='paid') or
             check_response.get('is_valid') is True or check_response.get('valid') is True)
    allowed = isinstance(owned_item,dict) and owned_item.get('canResellItem') is True
    allowed = allowed or check_response.get('canResellItem') is True or check_response.get('can_be_resold') is True
    if not valid:
        return Verification(False,False,'account_validity_unconfirmed')
    if not allowed:
        return Verification(True,False,'resale_rights_unconfirmed')
    return Verification(True,True,'verified_by_explicit_api_fields')
