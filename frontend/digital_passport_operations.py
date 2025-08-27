import hashlib
import json
from dataclasses import dataclass
from typing import Dict, Tuple, Any, List

import jcs

from DigitalPassport import DigitalPassport


@dataclass
class ProductionStep:
    """A production step in a CO2 offer."""
    name: str
    passport_data: Dict[str, Any]  # The passport package JSON of the machine
    co2eq: float
    reference_value: str
    quantity: float
    calculation_method: str = "GHG Protocol"
    device_id: str = ""  # Device ID for passport verification


@dataclass
class CO2Offer:
    """Complete CO2 offer with production steps."""
    name: str
    from_company: str  # Renamed from 'from' to avoid keyword conflict
    to_company: str  # Renamed from 'to' for consistency
    date: str
    product_name: str
    product_count: int
    production_steps: List[ProductionStep]
    nonce: str = ""  # Unique identifier to prevent collisions


def canonicalize_json(data: Any) -> bytes:
    """
    Canonicalize JSON data using JCS (JSON Canonicalization Scheme).
    
    Args:
        data: JSON-serializable data (dict, list, etc.)
        
    Returns:
        Canonicalized JSON as bytes
    """
    return jcs.canonicalize(data)


def calculate_subjson_hash(subjson_content: Any) -> str:
    """
    Calculate SHA-256 hash of a subjson using JCS canonicalization.
    
    Args:
        subjson_content: The subjson data (dict or string)
        
    Returns:
        Hexadecimal hash string
    """
    # If subjson_content is a string, parse it first
    if isinstance(subjson_content, str):
        subjson_data = json.loads(subjson_content)
    else:
        subjson_data = subjson_content

    # Canonicalize and hash
    canonical_bytes = canonicalize_json(subjson_data)
    return hashlib.sha256(canonical_bytes).hexdigest()


def calculate_passport_hash(mainjson: Dict[str, Any]) -> str:
    """
    Calculate the hash of the entire main JSON using JCS canonicalization.
    
    Args:
        mainjson: The main JSON object containing submodels
        
    Returns:
        The SHA-256 hash as a hexadecimal string
    """
    # Canonicalize the entire main JSON
    canonical_bytes = canonicalize_json(mainjson)

    # Calculate SHA-256 hash
    return hashlib.sha256(canonical_bytes).hexdigest()


def create_digital_passport(subjsons: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """
    Create a digital passport package with main JSON and subjsons.
    
    Args:
        subjsons: Dictionary mapping GUIDs to subjson data
                  (e.g., {"IDTA:nameplate:v3": {...}, "IDTA:co2:v1": {...}})
    
    Returns:
        Tuple of (package dict, final hash for blockchain)
        Package format:
        {
            "mainjson": {"submodels": {"GUID": "hash", ...}},
            "subjsons": [{"guid": "...", "content": {...}}, ...]
        }
    """
    # Create main JSON with hash values
    mainjson = {"submodels": {}}
    subjson_list = []

    for guid, subjson_data in subjsons.items():
        # Calculate hash for each subjson
        hash_value = calculate_subjson_hash(subjson_data)
        mainjson["submodels"][guid] = hash_value

        # Add to subjson list
        subjson_list.append({
            "guid": guid,
            "content": subjson_data
        })

    # Calculate the final hash of the main JSON
    final_hash = calculate_passport_hash(mainjson)

    # Create package
    package = {
        "mainjson": mainjson,
        "subjsons": subjson_list
    }

    return package, final_hash


def submit_to_blockchain(
        digital_passport: DigitalPassport,
        device_id: str,
        passport_hash: str
) -> str:
    """
    Submit a digital passport hash to the blockchain.
    
    Args:
        digital_passport: DigitalPassport contract interface
        device_id: Device identifier (with or without 0x prefix)
        passport_hash: The hash to store on blockchain (with or without 0x prefix)
        
    Returns:
        Transaction hash as a string
        
    Raises:
        Exception: If the transaction fails
    """
    # Ensure device_id has 0x prefix
    if not device_id.startswith("0x"):
        device_id = "0x" + device_id

    # Ensure passport_hash has 0x prefix
    if not passport_hash.startswith("0x"):
        passport_hash = "0x" + passport_hash

    # Submit to blockchain
    digital_passport.add_digital_passport_version(device_id, passport_hash)

    return passport_hash


def verify_from_blockchain(
        digital_passport: DigitalPassport,
        device_id: str,
        passport_hash: str
) -> bool:
    """
    Verify if a passport hash exists in the blockchain for a device.
    
    Args:
        digital_passport: DigitalPassport contract interface
        device_id: Device identifier
        passport_hash: The hash to verify
        
    Returns:
        True if the hash exists in blockchain, False otherwise
    """
    # Ensure device_id has 0x prefix
    if not device_id.startswith("0x"):
        device_id = "0x" + device_id

    # Get all passport versions for the device
    device_passports = digital_passport.get_passports(device_id)

    # Check if the hash exists in any version
    for passport in device_passports:
        # passport[1] contains the hash
        blockchain_hash = passport[1].hex()
        if blockchain_hash == passport_hash or "0x" + blockchain_hash == passport_hash:
            return True

    return False


def verify_complete_passport(
        digital_passport: DigitalPassport,
        device_id: str,
        package: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Verify a complete digital passport package.
    
    Args:
        digital_passport: DigitalPassport contract interface
        device_id: Device identifier
        package: The passport package containing mainjson and subjsons
                Format: {
                    "mainjson": {"submodels": {...}},
                    "subjsons": [{"guid": "...", "content": {...}}, ...]
                }
        
    Returns:
        Dictionary with verification results:
        {
            "blockchain_verified": bool,
            "manifest_hash": str,
            "subjson_results": [
                {
                    "guid": str,
                    "status": str ("verified", "mismatch", "missing"),
                    "expected_hash": str,
                    "actual_hash": str or None,
                    "details": str
                },
                ...
            ],
            "overall_status": str ("full", "partial", "failed")
        }
    """
    results = {
        "blockchain_verified": False,
        "manifest_hash": "",
        "subjson_results": [],
        "overall_status": "failed"
    }

    # Extract main JSON and subjsons from package
    mainjson = package.get("mainjson", {})
    subjson_list = package.get("subjsons", [])

    # Calculate the manifest hash
    manifest_hash = calculate_passport_hash(mainjson)
    results["manifest_hash"] = manifest_hash

    # Verify blockchain presence
    results["blockchain_verified"] = verify_from_blockchain(
        digital_passport, device_id, manifest_hash
    )

    # If not in blockchain, return early
    if not results["blockchain_verified"]:
        results["overall_status"] = "failed"
        return results

    # Convert subjson list to dict for easier lookup
    subjsons_dict = {item["guid"]: item["content"] for item in subjson_list}

    # Verify each subjson
    all_verified = True
    has_missing = False

    # Check all expected subjsons from main JSON
    submodels = mainjson.get("submodels", {})
    for guid, expected_hash in submodels.items():
        if guid in subjsons_dict:
            # Calculate actual hash
            actual_hash = calculate_subjson_hash(subjsons_dict[guid])

            if actual_hash == expected_hash:
                results["subjson_results"].append({
                    "guid": guid,
                    "status": "verified",
                    "expected_hash": expected_hash,
                    "actual_hash": actual_hash,
                    "details": "Subjson content matches expected hash"
                })
            else:
                results["subjson_results"].append({
                    "guid": guid,
                    "status": "mismatch",
                    "expected_hash": expected_hash,
                    "actual_hash": actual_hash,
                    "details": "Subjson content does not match expected hash"
                })
                all_verified = False
        else:
            # Subjson is missing
            results["subjson_results"].append({
                "guid": guid,
                "status": "missing",
                "expected_hash": expected_hash,
                "actual_hash": None,
                "details": "Subjson not provided for verification"
            })
            has_missing = True
            all_verified = False

    # Determine overall status
    if all_verified and not has_missing:
        results["overall_status"] = "full"
    elif has_missing and all(r["status"] != "mismatch" for r in results["subjson_results"]):
        results["overall_status"] = "partial"  # Some missing but no mismatches
    else:
        results["overall_status"] = "failed"

    return results


def create_co2_offer(offer: CO2Offer) -> Tuple[Dict[str, Any], str]:
    """
    Create a CO2 offer JSON and calculate its hash.
    
    Args:
        offer: CO2Offer object containing all offer details
        
    Returns:
        Tuple of (offer dict, hash for blockchain)
    """
    # Convert the offer to a dictionary
    offer_dict = {
        "name": offer.name,
        "from": offer.from_company,
        "to": offer.to_company,
        "date": offer.date,
        "product_name": offer.product_name,
        "product_count": offer.product_count,
        "nonce": offer.nonce,
        "production_steps": []
    }

    # Add production steps
    for step in offer.production_steps:
        step_dict = {
            "name": step.name,
            "passport_data": step.passport_data,
            "co2eq": step.co2eq,
            "reference_value": step.reference_value,
            "quantity": step.quantity,
            "calculation_method": step.calculation_method,
            "device_id": step.device_id
        }
        offer_dict["production_steps"].append(step_dict)

    # Calculate the hash using canonicalization
    offer_hash = hashlib.sha256(canonicalize_json(offer_dict)).hexdigest()

    return offer_dict, offer_hash


def propose_co2_offer_to_blockchain(
        digital_passport: DigitalPassport,
        offer_hash: str,
        recipient_address: str
) -> str:
    """
    Propose a CO2 offer to a recipient on the blockchain.
    
    Args:
        digital_passport: DigitalPassport contract interface
        offer_hash: The hash to store on blockchain (with or without 0x prefix)
        recipient_address: Address of the intended recipient
        
    Returns:
        Transaction hash as a string
        
    Raises:
        Exception: If the transaction fails
    """
    # Ensure offer_hash has 0x prefix
    if not offer_hash.startswith("0x"):
        offer_hash = "0x" + offer_hash

    # Submit to blockchain
    digital_passport.propose_co2_offer(offer_hash, recipient_address)

    return offer_hash


def accept_co2_offer_on_blockchain(
        digital_passport: DigitalPassport,
        offer_hash: str
) -> str:
    """
    Accept a CO2 offer on the blockchain.
    
    Args:
        digital_passport: DigitalPassport contract interface
        offer_hash: The hash of the offer to accept
        
    Returns:
        Transaction hash as a string
        
    Raises:
        Exception: If the transaction fails
    """
    # Ensure offer_hash has 0x prefix
    if not offer_hash.startswith("0x"):
        offer_hash = "0x" + offer_hash

    # Accept the offer
    digital_passport.accept_co2_offer(offer_hash)

    return offer_hash


def verify_co2_offer_from_blockchain(
        digital_passport: DigitalPassport,
        offer_hash: str
) -> bool:
    """
    Verify if a CO2 offer hash exists in the blockchain.
    
    Args:
        digital_passport: DigitalPassport contract interface
        offer_hash: The hash to verify
        
    Returns:
        True if the hash exists in blockchain, False otherwise
    """
    # Ensure offer_hash has 0x prefix
    if not offer_hash.startswith("0x"):
        offer_hash = "0x" + offer_hash

    # Check if the offer exists by getting status and checking if proposer is not zero address
    try:
        status = digital_passport.get_co2_offer_status(offer_hash)
        return status[0] != "0x0000000000000000000000000000000000000000"  # proposer != zero address
    except:
        return False


def get_co2_offer_status_from_blockchain(
        digital_passport: DigitalPassport,
        offer_hash: str
) -> Dict[str, Any]:
    """
    Get the status of a CO2 offer from the blockchain.
    
    Args:
        digital_passport: DigitalPassport contract interface
        offer_hash: The hash to check
        
    Returns:
        Dictionary with offer status information
    """
    # Ensure offer_hash has 0x prefix
    if not offer_hash.startswith("0x"):
        offer_hash = "0x" + offer_hash

    # Get offer status
    status = digital_passport.get_co2_offer_status(offer_hash)

    return {
        "proposer": status[0],
        "recipient": status[1],
        "proposer_accepted": status[2],
        "recipient_accepted": status[3],
        "proposal_timestamp": status[4],
        "acceptance_timestamp": status[5],
        "expired": status[6],
        "fully_accepted": status[2] and status[3] and not status[6]
        # proposer_accepted and recipient_accepted and not expired
    }


def verify_co2_offer_passports(
        digital_passport: DigitalPassport,
        offer_dict: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Verify all passport data in a CO2 offer and perform CO2 plausibility checks.
    
    Args:
        digital_passport: DigitalPassport contract interface
        offer_dict: The CO2 offer dictionary
        
    Returns:
        Dictionary with verification results for each production step
    """
    results = {
        "steps": [],
        "all_valid": True,
        "emissions_total": 0.0
    }

    # Calculate total emissions
    total_emissions = 0.0
    for step in offer_dict.get("production_steps", []):
        total_emissions += step.get("co2eq", 0) * step.get("quantity", 0)
    results["emissions_total"] = total_emissions

    for i, step in enumerate(offer_dict.get("production_steps", [])):
        step_result = {
            "name": step.get("name", f"Step {i + 1}"),
            "passport_verified": False,
            "passport_details": None,
            "emissions": step.get("co2eq", 0) * step.get("quantity", 0),
            "emissions_plausible": None,
            "emissions_information_text": "",
        }

        if "passport_data" in step and step["passport_data"]:
            # Extract device ID from passport data if available
            passport_data = step["passport_data"]

            # The passport data should have the structure with mainjson and subjsons
            # We need the device_id to be provided with the passport_data
            if "mainjson" in passport_data and "subjsons" in passport_data:
                # This is a valid passport package format
                # Since device_id is not stored in the passport itself,
                # it should be provided as part of the step data
                if "device_id" in step:
                    device_id = step["device_id"]

                    # Verify the passport
                    verification = verify_complete_passport(
                        digital_passport,
                        device_id,
                        passport_data
                    )

                    if not verification["blockchain_verified"]:
                        step_result["passport_details"] = {"error": "Passport is invalid"}
                        results["all_valid"] = False
                    else:
                        # Check if passport contains at least subjsons for co2 and nameplate
                        subjsons_dict = {item["guid"]: item["content"] for item in passport_data.get("subjsons", [])}
                        has_nameplate = any("nameplate" in guid.lower() for guid in subjsons_dict.keys())
                        has_co2 = any("co2" in guid.lower() for guid in subjsons_dict.keys())

                        if has_nameplate and has_co2:
                            step_result["passport_verified"] = verification["blockchain_verified"]
                            step_result["passport_details"] = verification

                            # CO2 plausibility: verify that co2 offer co2 parameters match values from passport
                            co2_subjson = None
                            for guid, content in subjsons_dict.items():
                                if "co2" in guid.lower():
                                    co2_subjson = content
                                    break

                            if co2_subjson:
                                # Extract CO2 parameters from passport
                                passport_co2eq = co2_subjson.get("co2eq")
                                passport_reference_value = co2_subjson.get("reference_value")
                                passport_quantity = co2_subjson.get("quantity")
                                passport_calculation_method = co2_subjson.get("calculation_method")

                                # Extract CO2 parameters from offer step
                                offer_co2eq = step.get("co2eq")
                                offer_reference_value = step.get("reference_value")
                                offer_quantity = step.get("quantity")
                                offer_calculation_method = step.get("calculation_method")

                                # Check if parameters match
                                parameters_match = (
                                        passport_co2eq == offer_co2eq and
                                        passport_reference_value == offer_reference_value and
                                        passport_quantity == offer_quantity and
                                        passport_calculation_method == offer_calculation_method
                                )

                                if parameters_match:
                                    step_result["emissions_plausible"] = True
                                    step_result["emissions_information_text"] = "CO2 parameters match passport data"
                                else:
                                    step_result["emissions_plausible"] = False
                                    mismatches = []
                                    if passport_co2eq != offer_co2eq:
                                        mismatches.append(f"co2eq: passport={passport_co2eq}, offer={offer_co2eq}")
                                    if passport_reference_value != offer_reference_value:
                                        mismatches.append(
                                            f"reference_value: passport={passport_reference_value}, offer={offer_reference_value}")
                                    if passport_quantity != offer_quantity:
                                        mismatches.append(
                                            f"quantity: passport={passport_quantity}, offer={offer_quantity}")
                                    if passport_calculation_method != offer_calculation_method:
                                        mismatches.append(
                                            f"calculation_method: passport={passport_calculation_method}, offer={offer_calculation_method}")

                                    step_result[
                                        "emissions_information_text"] = f"CO2 parameter mismatches: {'; '.join(mismatches)}"
                                    results["all_valid"] = False
                            else:
                                step_result["emissions_plausible"] = False
                                step_result["emissions_information_text"] = "No CO2 data found in passport"
                                results["all_valid"] = False
                        else:
                            missing_subjsons = []
                            if not has_nameplate:
                                missing_subjsons.append("nameplate")
                            if not has_co2:
                                missing_subjsons.append("co2")

                            step_result["passport_details"] = {
                                "error": f"Missing required subjsons: {', '.join(missing_subjsons)}"}
                            results["all_valid"] = False
                else:
                    step_result["passport_details"] = {"error": "No device_id provided for passport verification"}
                    results["all_valid"] = False
            else:
                step_result["passport_details"] = {"error": "Invalid passport data format"}
                results["all_valid"] = False
        else:
            step_result["passport_details"] = {"error": "No passport data provided"}
            results["all_valid"] = False

        results["steps"].append(step_result)

    return results
