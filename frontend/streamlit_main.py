import hashlib
import json
import os
import secrets
import sys
from datetime import datetime

import streamlit as st

from DigitalPassport import DigitalPassport
from digital_passport_operations import (
    create_digital_passport,
    submit_to_blockchain,
    verify_complete_passport,
    CO2Offer,
    ProductionStep,
    create_co2_offer,
    propose_co2_offer_to_blockchain,
    accept_co2_offer_on_blockchain,
    verify_co2_offer_from_blockchain,
    get_co2_offer_status_from_blockchain,
    verify_co2_offer_passports
)

if len(sys.argv) > 1:
    config_file = sys.argv[1]
    if not os.path.dirname(config_file):
        config_path = os.path.join(os.path.dirname(__file__), config_file)
    else:
        config_path = config_file
else:
    st.error("Error: No configuration file specified. Usage: streamlit run streamlit_main.py <config_file.json>")
    st.stop()

try:
    with open(config_path, 'r') as f:
        config = json.load(f)

    # Initialize the digital passport contract interface
    digital_passport = DigitalPassport(
        wallet_address=config['wallet_address'],
        private_key=config['private_key'],
        contract_address=config['contract_address'],
        ganache_url=config['ganache_url']
    )
except FileNotFoundError:
    st.error("Configuration file not found! Please ensure the configuration file exists and is accessible.")
    st.stop()
except KeyError as e:
    st.error(f"Missing configuration key: {e}")
    st.stop()
except Exception as e:
    st.error(f"Error loading configuration: {e}")
    st.stop()


def add_passport_version(device_id=None):
    """Common function to add a passport version to blockchain."""
    st.subheader("Passport Information")

    # Initialize subjson count in session state
    if 'subjson_count' not in st.session_state:
        st.session_state.subjson_count = 1

    # Collect subjsons
    subjsons = {}

    st.write("Add subjsons (submodels) to your digital passport:")

    for i in range(st.session_state.subjson_count):
        col1, col2 = st.columns([1, 3])

        with col1:
            guid = st.text_input(f"GUID #{i + 1}", key=f"guid_{i}",
                                 placeholder="e.g., nameplate")

        with col2:
            subjson_content = st.text_area(f"Subjson Content #{i + 1}", key=f"subjson_{i}",
                                           placeholder='{ "key": "value" }')

        if guid and subjson_content:
            try:
                # Parse JSON to validate it
                parsed_content = json.loads(subjson_content)
                subjsons[guid] = parsed_content
            except json.JSONDecodeError:
                st.error(f"Invalid JSON in subjson #{i + 1}")

    # Buttons to add/remove subjsons
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Add Another Subjson"):
            st.session_state.subjson_count += 1
            st.rerun()

    with col2:
        if st.session_state.subjson_count > 1 and st.button("Remove Last Subjson"):
            st.session_state.subjson_count -= 1
            st.rerun()

    # Create and preview passport
    if subjsons and st.button("Preview Digital Passport"):
        try:
            package, final_hash = create_digital_passport(subjsons)

            # Store in session state
            st.session_state.passport_package = package
            st.session_state.passport_hash = final_hash
            st.session_state.passport_device_id = device_id

        except Exception as e:
            st.error(f"Error creating passport: {str(e)}")

    # Display passport if it exists in session state
    if 'passport_package' in st.session_state and st.session_state.get('passport_device_id') == device_id:
        st.success("Digital Passport created successfully!")
        st.write(f"**Passport Hash:** {st.session_state.passport_hash}")

        # Show package JSON
        st.subheader("Passport Package")
        st.json(st.session_state.passport_package)

        # Download button
        package_json = json.dumps(st.session_state.passport_package, indent=2)
        st.download_button(
            label="Download Passport Package JSON",
            data=package_json,
            file_name=f"passport_{device_id or 'new'}.json",
            mime="application/json"
        )

        # Submit to blockchain
        if device_id:
            st.subheader("Submit to Blockchain")
            if st.button("Submit to Blockchain"):
                try:
                    tx_hash = submit_to_blockchain(digital_passport, device_id, st.session_state.passport_hash)
                    st.success(f"Successfully submitted to blockchain!")
                    st.write(f"Device ID: {device_id}")
                    st.write(f"Passport Hash: {tx_hash}")

                    # Clear session state
                    for key in ['passport_package', 'passport_hash', 'passport_device_id', 'subjson_count']:
                        if key in st.session_state:
                            del st.session_state[key]
                    for key in list(st.session_state.keys()):
                        if key.startswith(('guid_', 'subjson_')):
                            del st.session_state[key]
                except Exception as e:
                    st.error(f"Error submitting to blockchain: {str(e)}")


def page_create_new_passport():
    st.title("Create New Digital Passport")

    st.markdown("""
    Create a new digital passport for a device by providing its identifying information
    and passport data.
    """)

    # Input fields for device identification
    st.subheader("Device Identification")

    col1, col2, col3 = st.columns(3)

    with col1:
        public_key = st.text_input("Public Key Hash", help="Hash of the device's public key")

    with col2:
        manufacturer = st.text_input("Manufacturer", help="Device manufacturer name")

    with col3:
        serial_number = st.text_input("Serial Number", help="Device serial number")

    # Calculate device ID
    if public_key and manufacturer and serial_number:
        device_id_input = f"{public_key}{manufacturer}{serial_number}"
        device_id = "0x" + hashlib.sha256(device_id_input.encode()).hexdigest()

        st.info(f"**Calculated Device ID:** {device_id}")

        # Check if device already exists
        try:
            existing_passports = digital_passport.get_passports(device_id)
            if existing_passports:
                st.warning(f"This device already has {len(existing_passports)} passport version(s).")
                st.write("Latest owner:", existing_passports[-1][0])
            else:
                st.success("This is a new device - ready to create its first passport!")
        except Exception as e:
            st.error(f"Error checking device: {str(e)}")

        st.markdown("---")
        add_passport_version(device_id)
    else:
        st.info("Please fill in all device identification fields to continue.")


def page_update_passport():
    st.title("Update Existing Passport")

    st.markdown("""
    Add a new version to an existing digital passport. You must be the current owner
    of the device to add new versions.
    """)

    device_id = st.text_input("Device ID", placeholder="0x...")

    if device_id:
        if not device_id.startswith("0x"):
            device_id = "0x" + device_id

        try:
            existing_passports = digital_passport.get_passports(device_id)

            if not existing_passports:
                st.error("No passport found for this device ID.")
            else:
                st.success(f"Found {len(existing_passports)} passport version(s) for this device.")

                current_owner = existing_passports[-1][0]
                st.write(f"**Current Owner:** {current_owner}")

                if current_owner.lower() == digital_passport.wallet_address.lower():
                    st.success("You are the current owner and can add new versions.")

                    # Show passport history
                    with st.expander("View Passport History"):
                        for i, (owner, hash_val, auditors) in enumerate(existing_passports):
                            st.write(f"**Version {i + 1}:**")
                            st.write(f"- Owner: {owner}")
                            st.write(f"- Hash: 0x{hash_val.hex()}")
                            st.write(f"- Auditors: {len(auditors)}")
                            if auditors:
                                for auditor in auditors:
                                    st.write(f"  - {auditor}")

                    st.markdown("---")
                    add_passport_version(device_id)
                else:
                    st.error("You are not the current owner and cannot add new versions.")
                    st.info(f"Current owner address: {current_owner}")
                    st.info(f"Your address: {digital_passport.wallet_address}")

        except Exception as e:
            st.error(f"Error checking device: {str(e)}")


def page_transfer_ownership():
    st.title("Transfer Device Ownership")

    st.markdown("""
    Transfer ownership of a device to another registered user. You must be the current
    owner to transfer the device.
    """)

    device_id = st.text_input("Device ID", placeholder="0x...")
    new_owner_address = st.text_input("New Owner Address", placeholder="0x...")

    if device_id:
        if not device_id.startswith("0x"):
            device_id = "0x" + device_id

        try:
            existing_passports = digital_passport.get_passports(device_id)

            if not existing_passports:
                st.error("No passport found for this device ID.")
            else:
                current_owner = existing_passports[-1][0]
                st.write(f"**Current Owner:** {current_owner}")

                if current_owner.lower() == digital_passport.wallet_address.lower():
                    st.success("You are the current owner.")

                    # Check if new owner is registered
                    if new_owner_address:
                        try:
                            user_addresses, user_names = digital_passport.get_all_users()
                            user_dict = dict(zip([addr.lower() for addr in user_addresses], user_names))

                            if new_owner_address.lower() in user_dict:
                                st.info(f"New owner: {user_dict[new_owner_address.lower()]}")

                                if st.button("Transfer Ownership"):
                                    try:
                                        digital_passport.change_device_owner(device_id, new_owner_address)
                                        st.success(f"Ownership transferred successfully to {new_owner_address}!")
                                    except Exception as e:
                                        st.error(f"Error transferring ownership: {str(e)}")
                            else:
                                st.warning("The new owner address is not a registered user.")
                                st.info("Only registered users can own devices.")
                        except Exception as e:
                            st.error(f"Error checking user registration: {str(e)}")
                else:
                    st.error("You are not the current owner and cannot transfer this device.")

        except Exception as e:
            st.error(f"Error checking device: {str(e)}")


def page_audit_passport():
    st.title("Audit Digital Passport")

    st.markdown("""
    Audit a digital passport version. Only registered auditors can perform audits.
    """)

    # Check if user is an auditor
    try:
        auditor_addresses, auditor_names = digital_passport.get_all_auditors()
        auditor_dict = dict(zip([addr.lower() for addr in auditor_addresses], auditor_names))

        if digital_passport.wallet_address.lower() in auditor_dict:
            st.success(f"You are a registered auditor: {auditor_dict[digital_passport.wallet_address.lower()]}")

            device_id = st.text_input("Device ID", placeholder="0x...")

            if device_id:
                if not device_id.startswith("0x"):
                    device_id = "0x" + device_id

                # Get passport versions
                try:
                    existing_passports = digital_passport.get_passports(device_id)

                    if not existing_passports:
                        st.error("No passport found for this device ID.")
                    else:
                        st.success(f"Found {len(existing_passports)} passport version(s).")

                        # Select version to audit
                        version_options = []
                        for i, (owner, hash_val, auditors) in enumerate(existing_passports):
                            audit_status = "✅ Audited" if digital_passport.wallet_address in auditors else "❌ Not Audited"
                            version_options.append(f"Version {i + 1} - Owner: {owner[:10]}... - {audit_status}")

                        selected_version = st.selectbox("Select Version to Audit",
                                                        options=range(len(version_options)),
                                                        format_func=lambda x: version_options[x])

                        # Show version details
                        owner, hash_val, auditors = existing_passports[selected_version]
                        st.write(f"**Version Details:**")
                        st.write(f"- Owner: {owner}")
                        st.write(f"- Hash: 0x{hash_val.hex()}")
                        st.write(f"- Number of Audits: {len(auditors)}")

                        if auditors:
                            st.write("**Existing Auditors:**")
                            for auditor in auditors:
                                if auditor in auditor_dict:
                                    st.write(f"- {auditor_dict[auditor]} ({auditor})")
                                else:
                                    st.write(f"- {auditor}")

                        # Audit button
                        if digital_passport.wallet_address not in auditors:
                            if st.button("Perform Audit"):
                                try:
                                    digital_passport.do_audit(device_id, selected_version)
                                    st.success("Audit completed successfully!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Error performing audit: {str(e)}")
                        else:
                            st.info("You have already audited this version.")

                except Exception as e:
                    st.error(f"Error retrieving passport: {str(e)}")
        else:
            st.error("You are not a registered auditor.")
            st.info("Please contact the contract owner to register as an auditor.")

    except Exception as e:
        st.error(f"Error checking auditor status: {str(e)}")


def page_verify_passport():
    st.title("Verify Digital Passport")

    st.markdown("""
    Verify a digital passport by uploading the passport package JSON file.
    The system will check the blockchain to confirm authenticity.
    """)

    # File upload
    uploaded_file = st.file_uploader("Upload Passport Package JSON", type=["json"])

    if uploaded_file is not None:
        try:
            package = json.load(uploaded_file)
            device_id = st.text_input("Device ID", placeholder="0x...",
                                      help="Enter the device ID for this passport")
            if device_id:
                if not device_id.startswith("0x"):
                    device_id = "0x" + device_id

                # Verify the passport
                if st.button("Verify Passport"):
                    with st.spinner("Verifying passport..."):
                        verification_result = verify_complete_passport(
                            digital_passport, device_id, package
                        )

                    # Display results
                    st.subheader("Verification Results")

                    # Overall status
                    if verification_result["overall_status"] == "full":
                        st.success("Full Verification: Passport is completely valid!")
                    elif verification_result["overall_status"] == "partial":
                        st.warning("Partial Verification: Some subjsons are missing")
                    else:
                        st.error("Verification Failed")

                    # Blockchain verification
                    col1, col2 = st.columns(2)
                    with col1:
                        if verification_result["blockchain_verified"]:
                            st.success("Blockchain Verified")
                        else:
                            st.error("Not Found in Blockchain")

                    with col2:
                        st.write(f"**Manifest Hash:** `{verification_result['manifest_hash']}`")

                    # Subjson verification details
                    if verification_result["subjson_results"]:
                        st.subheader("Subjson Verification Details")

                        for result in verification_result["subjson_results"]:
                            with st.expander(f"{result['guid']} - {result['status'].upper()}"):
                                st.write(f"**Status:** {result['status']}")
                                st.write(f"**Expected Hash:** `{result['expected_hash']}`")
                                if result['actual_hash']:
                                    st.write(f"**Actual Hash:** `{result['actual_hash']}`")
                                st.write(f"**Details:** {result['details']}")

                    # Show passport history
                    st.subheader("Device Passport History")
                    try:
                        passport_history = digital_passport.get_passports(device_id)

                        if passport_history:
                            st.write(f"This device has {len(passport_history)} passport version(s):")

                            for i, (owner, hash_val, auditors) in enumerate(passport_history):
                                with st.expander(f"Version {i + 1}"):
                                    st.write(f"**Owner:** {owner}")
                                    st.write(f"**Hash:** 0x{hash_val.hex()}")
                                    if hash_val.hex() == verification_result['manifest_hash']:
                                        st.success("This is the version you're verifying!")
                                    st.write(f"**Number of Audits:** {len(auditors)}")
                                    if auditors:
                                        st.write("**Auditors:**")
                                        for auditor in auditors:
                                            st.write(f"- {auditor}")
                        else:
                            st.info("No passport history found for this device.")

                    except Exception as e:
                        st.error(f"Error retrieving history: {str(e)}")

        except json.JSONDecodeError:
            st.error("Invalid JSON file. Please upload a valid passport package.")
        except Exception as e:
            st.error(f"Error processing file: {str(e)}")


def page_invalidate_passport():
    st.title("Invalidate Digital Passport")

    st.markdown("""
    Invalidate a device's digital passport.
    """)

    device_id = st.text_input("Device ID", placeholder="0x...")

    if device_id:
        if not device_id.startswith("0x"):
            device_id = "0x" + device_id

        # Check device ownership
        try:
            existing_passports = digital_passport.get_passports(device_id)

            if not existing_passports:
                st.error("No passport found for this device ID.")
            else:
                current_owner = existing_passports[-1][0]
                st.write(f"**Current Owner:** {current_owner}")

                # Check if already invalidated
                if current_owner == "0x0000000000000000000000000000000000000000":
                    st.error("This device is already invalidated.")
                elif current_owner.lower() == digital_passport.wallet_address.lower():
                    st.success("You are the current owner.")

                    # Show device history
                    with st.expander("View Device History"):
                        for i, (owner, hash_val, auditors) in enumerate(existing_passports):
                            st.write(f"**Version {i + 1}:**")
                            st.write(f"- Owner: {owner}")
                            st.write(f"- Hash: 0x{hash_val.hex()}")
                            st.write(f"- Auditors: {len(auditors)}")

                    # Confirmation section
                    st.warning("**Important:** Invalidating a passport will:\n"
                               "- Prevent any future passport updates\n"
                               "- Keep the passport history for audit purposes\n"
                               "- This action cannot be undone!")

                    # Double confirmation
                    confirm_text = st.text_input(
                        "Type 'INVALIDATE' to confirm:",
                        placeholder="Type INVALIDATE to confirm"
                    )

                    if confirm_text == "INVALIDATE":
                        if st.button("Invalidate Passport", type="primary"):
                            try:
                                # Transfer to zero address
                                zero_address = "0x0000000000000000000000000000000000000000"
                                digital_passport.change_device_owner(device_id, zero_address)
                                st.write("Passport invalidated successfully!")

                                # Clear the confirmation field
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error invalidating passport: {str(e)}")
                    elif confirm_text:
                        st.error("Please type 'INVALIDATE' exactly to confirm.")
                else:
                    st.error("You are not the current owner and cannot invalidate this device.")
                    st.info(f"Current owner address: {current_owner}")
                    st.info(f"Your address: {digital_passport.wallet_address}")

        except Exception as e:
            st.error(f"Error checking device: {str(e)}")


def page_passport_history():
    st.title("View Passport History")

    st.markdown("""
    View the complete history of passport versions for a device.
    """)

    device_id = st.text_input("Device ID", placeholder="0x...")

    if device_id:
        if not device_id.startswith("0x"):
            device_id = "0x" + device_id

        try:
            passport_history = digital_passport.get_passports(device_id)

            if passport_history:
                st.success(f"Found {len(passport_history)} passport version(s) for this device.")

                # Display each version
                for i, (owner, hash_val, auditors) in enumerate(passport_history):
                    with st.container(border=True):
                        st.subheader(f"Version {i + 1}")

                        col1, col2 = st.columns(2)

                        with col1:
                            st.write("**Owner:**")
                            st.code(owner)

                            # Check if owner is registered
                            try:
                                user_addresses, user_names = digital_passport.get_all_users()
                                user_dict = dict(zip([addr.lower() for addr in user_addresses], user_names))
                                if owner.lower() in user_dict:
                                    st.write(f"Name: {user_dict[owner.lower()]}")
                            except:
                                pass

                        with col2:
                            st.write("**Passport Hash:**")
                            st.code(f"0x{hash_val.hex()}")

                        # Auditor information
                        st.write(f"**Number of Audits:** {len(auditors)}")

                        if auditors:
                            st.write("**Auditors:**")
                            try:
                                auditor_addresses, auditor_names = digital_passport.get_all_auditors()
                                auditor_dict = dict(zip([addr.lower() for addr in auditor_addresses], auditor_names))

                                for auditor in auditors:
                                    if auditor.lower() in auditor_dict:
                                        st.write(f"- {auditor_dict[auditor.lower()]} ({auditor})")
                                    else:
                                        st.write(f"- {auditor}")
                            except:
                                for auditor in auditors:
                                    st.write(f"- {auditor}")
                        else:
                            st.info("This version has not been audited yet.")

                        # Ownership transfer indicator
                        if i > 0 and owner != passport_history[i - 1][0]:
                            st.warning(f"Ownership transferred from {passport_history[i - 1][0][:10]}...")

                # Summary statistics
                st.subheader("Summary")
                st.write(f"- Total versions: {len(passport_history)}")
                st.write(f"- Current owner: {passport_history[-1][0]}")
                st.write(f"- Total audits across all versions: {sum(len(p[2]) for p in passport_history)}")

                # Unique owners count
                unique_owners = len(set(p[0] for p in passport_history))
                st.write(f"- Unique owners: {unique_owners}")

            else:
                st.warning("No passport found for this device ID.")

        except Exception as e:
            st.error(f"Error retrieving passport history: {str(e)}")


def page_home():
    st.title("Digital Passport System")

    st.markdown("""
    Welcome to the Digital Passport System! This application helps manage and verify digital passports 
    for industrial devices and components using blockchain technology.
    """)

    st.markdown("### Key Features")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("""
        #### Create & Manage Passports
        - Create new digital passports
        - Add passport versions to the blockchain
        - View passport history
        """)

    with col2:
        st.markdown("""
        #### Verification & CO₂ Tracking
        - Verify digital passports
        - Create and verify CO₂ offers
        - View audit trails
        """)

    st.markdown("### Getting Started")
    st.markdown("""
    1. **Ensure You Are Registered**
       - Check the "Account Status" page to see your current permissions
       - Only registered users can create and own digital passports
       - The contract owner can add new users on the "Authorized Users" page
       
    2. **Create a New Digital Passport**
       - Go to "Create Digital Passport" page
       - Enter device identification (public key, manufacturer, serial number)
       - Add subjsons (submodels) with JSON data
       - Preview and submit to blockchain
       
    3. **Update Existing Passports**
       - Use "Update Passport" page to add new versions
       - Enter device ID and add new subjson data
       - Only current owners can update their devices
       
    4. **Verify Passports**
       - Go to "Verify Digital Passport" page
       - Upload passport package JSON file
       - Enter device ID to verify against blockchain
       - View detailed verification results and history
    """)


def page_users():
    st.title("Authorized Users")

    # Add new user section
    st.subheader("Add New User")
    user_address = st.text_input("User Address", key="user_address")
    user_name = st.text_input("User Name", key="user_name")

    if st.button("Add User"):
        if user_address and user_name:
            try:
                digital_passport.add_user(user_address, user_name)
                st.success(f"User {user_name} added successfully!")
            except Exception as e:
                st.error(f"Error adding user: {str(e)}")
        else:
            st.warning("Please fill in both address and name fields")

    # View existing users section
    st.subheader("Registered Users")
    if st.button("Refresh User List"):
        try:
            user_addresses, user_names = digital_passport.get_all_users()
            if len(user_addresses) > 0:
                st.write("Currently registered users:")
                for address, name in zip(user_addresses, user_names):
                    container = st.container(border=True)
                    container.write(f"Address: {address}")
                    container.write(f"Name: {name}")
            else:
                st.info("No users are currently registered.")
        except Exception as e:
            st.error(f"Error retrieving user list: {str(e)}")


def page_auditors():
    st.title("Authorized Auditors")

    # Add new auditor section
    st.subheader("Add New Auditor")
    auditor_address = st.text_input("Auditor Address", key="auditor_address")
    auditor_name = st.text_input("Auditor Name", key="auditor_name")

    if st.button("Add Auditor"):
        if auditor_address and auditor_name:
            try:
                digital_passport.add_auditor(auditor_address, auditor_name)
                st.success(f"Auditor {auditor_name} added successfully!")
            except Exception as e:
                st.error(f"Error adding auditor: {str(e)}")
        else:
            st.warning("Please fill in both address and name fields")

    # View existing auditors section
    st.subheader("Registered Auditors")
    if st.button("Refresh Auditor List"):
        try:
            auditor_addresses, auditor_names = digital_passport.get_all_auditors()
            if len(auditor_addresses) > 0:
                st.write("Currently registered auditors:")
                for address, name in zip(auditor_addresses, auditor_names):
                    container = st.container(border=True)
                    container.write(f"Address: {address}")
                    container.write(f"Name: {name}")
            else:
                st.info("No auditors are currently registered.")
        except Exception as e:
            st.error(f"Error retrieving auditor list: {str(e)}")


def page_account():
    st.title("My Account Status")

    # Get current account from the digital passport instance
    current_account = digital_passport.wallet_address

    st.subheader("Current Account Information")
    st.write(f"**Account Address:** {current_account}")

    # Check if current account is the contract owner
    # The contract owner is the address that deployed the contract
    contract_owner = digital_passport.get_owner()
    st.write(f"**Contract Owner Address:** {contract_owner}")
    is_owner = current_account.lower() == contract_owner.lower()

    # Check if current account is a registered user
    try:
        user_addresses, user_names = digital_passport.get_all_users()
        user_dict = dict(zip([addr.lower() for addr in user_addresses], user_names))
        is_user = current_account.lower() in user_dict
        user_name = user_dict.get(current_account.lower(), "Not registered")
    except:
        is_user = False
        user_name = "Error checking status"

    # Check if current account is a registered auditor
    try:
        auditor_addresses, auditor_names = digital_passport.get_all_auditors()
        auditor_dict = dict(zip([addr.lower() for addr in auditor_addresses], auditor_names))
        is_auditor = current_account.lower() in auditor_dict
        auditor_name = auditor_dict.get(current_account.lower(), "Not registered")
    except:
        is_auditor = False
        auditor_name = "Error checking status"

    # Display role status
    st.subheader("Role Status")

    if is_owner:
        st.success("Contract Owner")
        st.write("You have full administrative privileges")
    else:
        st.info("Not Contract Owner")

    if is_user:
        st.success(f"Registered User: {user_name}")
        st.write("You can add digital passport versions")
    else:
        st.info("Not a Registered User")

    if is_auditor:
        st.success(f"Registered Auditor: {auditor_name}")
        st.write("You can audit digital passports")
    else:
        st.info("Not a Registered Auditor")


def page_create_co2_offer():
    st.title("Create CO₂ Offer")

    st.markdown("""
    Create a CO₂ offer that tracks carbon emissions across production steps.
    Each step can include passport data from the responsible machine.
    """)

    if 'co2_production_steps' not in st.session_state:
        st.session_state.co2_production_steps = []

    st.subheader("Offer Information")
    col1, col2 = st.columns(2)
    with col1:
        offer_name = st.text_input("Offer Name", placeholder="CO₂ offer for product X")
        from_company = st.text_input("From Company", placeholder="Supplier GmbH")
        product_name = st.text_input("Product Name", placeholder="Product XYZ")

    with col2:
        to_company = st.text_input("To Company", placeholder="Customer AG")
        offer_date = st.date_input("Offer Date").strftime("%Y-%m-%d")
        product_count = st.number_input("Product Count", min_value=1, value=1)

    st.subheader("Proposal Details")
    col1, col2 = st.columns(2)

    with col1:
        # Get all registered users for recipient selection
        try:
            user_addresses, user_names = digital_passport.get_all_users()
            user_options = {f"{name} ({addr})": addr for addr, name in zip(user_addresses, user_names)}

            # Remove current user from options
            current_user = digital_passport.wallet_address
            user_options = {k: v for k, v in user_options.items() if v.lower() != current_user.lower()}

            if user_options:
                selected_recipient = st.selectbox("Select Recipient", options=list(user_options.keys()))
                recipient_address = user_options[selected_recipient]
            else:
                st.error("No other registered users found. Cannot create offer.")
                recipient_address = None
        except Exception as e:
            st.error(f"Error loading users: {str(e)}")
            recipient_address = None

    with col2:
        # Generate unique 256-bit nonce (hidden from user)
        if 'co2_nonce' not in st.session_state:
            st.session_state.co2_nonce = secrets.token_hex(32)  # 256 bits = 32 bytes
        nonce = st.session_state.co2_nonce
        st.info(f"Nonce: {nonce[:8]}... (auto-generated)")

    # Production Steps
    st.subheader("Production Steps")

    # Add new production step
    with st.expander("Add New Production Step"):
        step_name = st.text_input("Step Name", key="new_step_name")
        col1, col2 = st.columns(2)

        with col1:
            co2eq = st.number_input("CO₂ per unit (kg)", min_value=0.0, key="new_co2eq")
            reference_value = st.text_input("Reference Value", placeholder="e.g., kg, kWh", key="new_ref_value")

        with col2:
            quantity = st.number_input("Quantity", min_value=0.0, key="new_quantity")
            calculation_method = st.text_input("Calculation Method", value="GHG Protocol", key="new_calc_method")

        # Upload passport for this step
        passport_file = st.file_uploader("Upload Machine Passport (JSON)", type=['json'], key="new_passport")
        device_id = st.text_input("Device ID (if passport uploaded)", placeholder="0x...", key="new_device_id")

        if st.button("Add Production Step"):
            if step_name and co2eq >= 0 and reference_value and quantity >= 0:
                passport_data = {}
                if passport_file:
                    try:
                        passport_data = json.load(passport_file)
                    except:
                        st.error("Invalid passport JSON file")
                        passport_data = {}

                step = {
                    "name": step_name,
                    "co2eq": co2eq,
                    "reference_value": reference_value,
                    "quantity": quantity,
                    "calculation_method": calculation_method,
                    "passport_data": passport_data,
                    "device_id": device_id if passport_data else ""
                }
                st.session_state.co2_production_steps.append(step)
                st.success(f"Added step: {step_name}")
                st.rerun()
            else:
                st.error("Please fill in all required fields")

    # Display existing steps
    if st.session_state.co2_production_steps:
        st.write("### Current Production Steps:")

        total_co2 = 0
        for i, step in enumerate(st.session_state.co2_production_steps):
            step_co2 = step["co2eq"] * step["quantity"]
            total_co2 += step_co2

            with st.container(border=True):
                col1, col2, col3 = st.columns([3, 2, 1])

                with col1:
                    st.write(f"**{i + 1}. {step['name']}**")
                    st.write(
                        f"{step['co2eq']} kg CO₂ per {step['reference_value']} × {step['quantity']} = {step_co2:.2f} kg")
                    if step['passport_data']:
                        st.write("Passport attached")
                    else:
                        st.write("No passport")

                with col2:
                    st.write(f"Method: {step['calculation_method']}")

                with col3:
                    if st.button(f"Remove", key=f"remove_{i}"):
                        st.session_state.co2_production_steps.pop(i)
                        st.rerun()

        st.info(f"**Total CO₂ Emissions: {total_co2:.2f} kg**")

        # Create the offer
        st.subheader("Create Offer")

        if offer_name and from_company and to_company and product_name and recipient_address and nonce:
            if st.button("Generate CO₂ Offer", type="primary"):
                try:
                    # Create ProductionStep objects
                    production_steps = []
                    for step in st.session_state.co2_production_steps:
                        prod_step = ProductionStep(
                            name=step["name"],
                            passport_data=step["passport_data"],
                            co2eq=step["co2eq"],
                            reference_value=step["reference_value"],
                            quantity=step["quantity"],
                            calculation_method=step["calculation_method"],
                            device_id=step.get("device_id", "")
                        )
                        production_steps.append(prod_step)

                    # Create CO2Offer object
                    offer = CO2Offer(
                        name=offer_name,
                        from_company=from_company,
                        to_company=to_company,
                        date=offer_date,
                        product_name=product_name,
                        product_count=product_count,
                        production_steps=production_steps,
                        nonce=nonce
                    )

                    offer_dict, offer_hash = create_co2_offer(offer)

                    # Store in session state
                    st.session_state.co2_offer_dict = offer_dict
                    st.session_state.co2_offer_hash = offer_hash
                    st.session_state.co2_recipient_address = recipient_address

                    st.success("CO₂ Offer created successfully!")
                    st.write(f"**Offer Hash:** {offer_hash}")

                except Exception as e:
                    st.error(f"Error creating offer: {str(e)}")
        else:
            st.warning("Please fill in all offer information fields and select a recipient")
    else:
        st.info("No production steps added yet. Add at least one step to create an offer.")

    # Display generated offer if it exists in session state
    if 'co2_offer_dict' in st.session_state and 'co2_offer_hash' in st.session_state:
        st.markdown("---")
        st.subheader("Generated CO₂ Offer")
        st.success("CO₂ Offer ready!")
        st.write(f"**Offer Hash:** {st.session_state.co2_offer_hash}")

        with st.expander("View Offer JSON"):
            st.json(st.session_state.co2_offer_dict)

        # Download button
        offer_json = json.dumps(st.session_state.co2_offer_dict, indent=2)
        st.download_button(
            label="Download CO₂ Offer JSON",
            data=offer_json,
            file_name=f"co2_offer_{st.session_state.co2_offer_hash[:8]}.json",
            mime="application/json"
        )

        st.subheader("Propose to Blockchain")
        if st.button("Propose CO₂ Offer to Recipient"):
            try:
                tx_hash = propose_co2_offer_to_blockchain(
                    digital_passport,
                    st.session_state.co2_offer_hash,
                    st.session_state.co2_recipient_address
                )
                st.success(f"Successfully proposed to blockchain!")
                st.write(f"Offer Hash: {tx_hash}")
                st.write(f"Recipient: {st.session_state.co2_recipient_address}")

                # Clear session state after successful submission
                st.session_state.co2_production_steps = []
                if 'co2_offer_dict' in st.session_state:
                    del st.session_state.co2_offer_dict
                if 'co2_offer_hash' in st.session_state:
                    del st.session_state.co2_offer_hash
                if 'co2_recipient_address' in st.session_state:
                    del st.session_state.co2_recipient_address
                if 'co2_nonce' in st.session_state:
                    del st.session_state.co2_nonce
                st.rerun()
            except Exception as e:
                st.error(f"Error proposing to blockchain: {str(e)}")


def page_co2_offer():
    st.title("Verify CO₂ Offer")

    st.markdown("""
    Upload a CO₂ offer to view its details, verify its authenticity, and take actions if you're involved.
    """)

    uploaded_file = st.file_uploader("Select the CO₂ offer", type=["json"])

    if uploaded_file is not None:
        try:
            offer_dict = json.load(uploaded_file)

            # Calculate offer hash
            from digital_passport_operations import canonicalize_json
            offer_hash = hashlib.sha256(canonicalize_json(offer_dict)).hexdigest()

            # Initialize or check session state for this offer
            if f"co2_verification_{offer_hash}" not in st.session_state:
                st.session_state[f"co2_verification_{offer_hash}"] = None

            if st.button("Submit"):
                with st.spinner("Verifying CO₂ offer..."):
                    # Get verification results
                    blockchain_verified = verify_co2_offer_from_blockchain(digital_passport, offer_hash)
                    passport_verification = verify_co2_offer_passports(digital_passport, offer_dict)
                    status = None

                    if blockchain_verified:
                        status = get_co2_offer_status_from_blockchain(digital_passport, offer_hash)

                    # Store results in session state
                    st.session_state[f"co2_verification_{offer_hash}"] = {
                        "blockchain_verified": blockchain_verified,
                        "passport_verification": passport_verification,
                        "status": status
                    }

            # Get verification results from session state
            verification_data = st.session_state[f"co2_verification_{offer_hash}"]

            # Only display results if verification has been run
            if verification_data:
                blockchain_verified = verification_data["blockchain_verified"]
                passport_verification = verification_data["passport_verification"]
                status = verification_data["status"]

                # Display verification status
                if blockchain_verified and passport_verification['all_valid']:
                    # Check emissions plausibility
                    all_emissions_plausible = all(
                        step.get('emissions_plausible', True)
                        for step in passport_verification['steps']
                    )
                    if all_emissions_plausible:
                        st.success("Verification of the CO₂ offer completed.")
                    else:
                        st.warning("Verification completed with some CO₂ plausibility issues.")
                elif blockchain_verified:
                    st.warning("Verification completed with passport verification issues.")
                else:
                    st.error("Verification failed - offer not found on blockchain.")

                st.markdown(f"# {offer_dict.get('name', 'CO₂ Offer')}")

                with st.container(border=True):
                    st.subheader("Overview")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.write("**Proposer:**", offer_dict.get('from', 'N/A'))
                        st.write("**Recipient:**", offer_dict.get('to', 'N/A'))
                        if offer_dict.get('date'):
                            try:
                                # Handle date formatting
                                date_str = offer_dict['date']
                                if 'T' in date_str:
                                    date_obj = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                                else:
                                    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
                                st.write("**Date of issue:**", date_obj.strftime("%d.%m.%Y"))
                            except:
                                st.write("**Date of issue:**", offer_dict.get('date', 'N/A'))
                    with col2:
                        st.write("**Product name:**", offer_dict.get('product_name', 'N/A'))
                        st.write("**Number of parts:**", offer_dict.get('product_count', 'N/A'))

                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.write("")
                        st.markdown("### Total predicted CO₂ emissions")
                    with col2:
                        total_emissions = passport_verification.get('emissions_total', 0)
                        st.metric(label="CO₂ emissions", value=f"{total_emissions:.2f} kg")

                st.write("")
                st.markdown("### Detailed CO₂ value chain")

                for index, step_result in enumerate(passport_verification['steps']):
                    with st.container(border=True):
                        col1, col2 = st.columns([2, 1])
                        with col1:
                            st.text(f"Step {index + 1}")
                            st.markdown(f"### {step_result['name']}")

                            # Show verification status
                            if step_result['passport_verified']:
                                if step_result.get('emissions_plausible', True):
                                    st.success("Digital passport was successfully verified and CO₂ data is plausible.")
                                else:
                                    st.warning("Digital passport verified but CO₂ data has plausibility issues.")
                            else:
                                st.error("Digital passport verification failed.")

                        with col2:
                            st.write("")
                            step_emissions = step_result.get('emissions', 0)
                            st.metric(label="CO₂ emissions", value=f"{step_emissions:.2f} kg")

                        with st.expander("See details"):
                            # Show passport verification details
                            if step_result['passport_verified']:
                                st.success("Passport verified on blockchain")
                                if step_result['passport_details']:
                                    details = step_result['passport_details']
                                    st.write(f"**Passport Status:** {details.get('overall_status', 'unknown')}")

                                    if details.get('subjson_results'):
                                        st.write("**Subjson Verification:**")
                                        for subjson in details['subjson_results']:
                                            status_icon = "[VERIFIED]" if subjson['status'] == 'verified' else "[NOT VERIFIED]"
                                            st.write(f"{status_icon} {subjson['guid']}: {subjson['status']}")
                            else:
                                st.error("Passport verification failed")
                                if step_result['passport_details'] and 'error' in step_result['passport_details']:
                                    st.write(f"**Error:** {step_result['passport_details']['error']}")

                            # Show CO2 plausibility details
                            if step_result.get('emissions_plausible') is not None:
                                if step_result['emissions_plausible']:
                                    st.success("CO₂ emissions data is plausible")
                                else:
                                    st.error("CO₂ emissions data has issues")
                                st.write(f"**Details:** {step_result.get('emissions_information_text', 'N/A')}")

                if status:
                    st.markdown("---")
                    st.subheader("Blockchain Status")

                    col1, col2, col3 = st.columns(3)
                    with col1:
                        if status['recipient_accepted']:
                            st.success("Recipient Accepted")
                        else:
                            st.error("Recipient Not Accepted")
                    with col2:
                        if status['proposer_accepted']:
                            st.success("Proposer Accepted")
                        else:
                            st.error("Proposer Not Accepted")
                    with col3:
                        if status['expired']:
                            st.error("EXPIRED")
                        elif status['fully_accepted']:
                            st.success("BINDING CONTRACT")
                        else:
                            st.info("Pending")

                # Show actions only if user is involved
                current_user = digital_passport.wallet_address
                if status and not status['expired']:
                    user_is_involved = (
                            current_user.lower() == status['proposer'].lower() or
                            current_user.lower() == status['recipient'].lower()
                    )

                    if user_is_involved:

                        # Recipient acceptance
                        if (current_user.lower() == status['recipient'].lower() and
                                not status['recipient_accepted']):

                            st.info("You are the intended recipient of this offer.")
                            st.markdown("---")
                            st.subheader("Available Actions")
                            if st.button("Accept as Recipient", type="primary"):
                                try:
                                    accept_co2_offer_on_blockchain(digital_passport, offer_hash)
                                    # Update status immediately after successful acceptance
                                    updated_status = get_co2_offer_status_from_blockchain(digital_passport, offer_hash)
                                    st.session_state[f"co2_verification_{offer_hash}"]["status"] = updated_status
                                    st.success("Successfully accepted the offer!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Error accepting offer: {str(e)}")

                        # Proposer final acceptance
                        elif (current_user.lower() == status['proposer'].lower() and
                              status['recipient_accepted'] and
                              not status['proposer_accepted']):

                            st.info("The recipient has accepted. You can now confirm to make it binding.")

                            st.markdown("---")
                            st.subheader("Available Actions")
                            if st.button("Confirm as Proposer (Make Binding)", type="primary"):
                                try:
                                    accept_co2_offer_on_blockchain(digital_passport, offer_hash)
                                    # Update status immediately after successful acceptance
                                    updated_status = get_co2_offer_status_from_blockchain(digital_passport, offer_hash)
                                    st.session_state[f"co2_verification_{offer_hash}"]["status"] = updated_status
                                    st.success("Offer confirmed! This is now a binding contract.")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Error confirming offer: {str(e)}")

        except json.JSONDecodeError:
            st.error("Invalid JSON file. Please upload a valid CO₂ offer JSON file.")
        except Exception as e:
            st.error(f"Error processing file: {str(e)}")
    else:
        st.info("Please upload a CO₂ offer JSON file to proceed.")


pages = {
    "Home": [
        st.Page(page_home, title="Welcome"),
    ],
    "CO₂ Management": [
        st.Page(page_create_co2_offer, title="Create CO₂ Offer"),
        st.Page(page_co2_offer, title="Verify CO₂ Offer"),
    ],
    "Passport Management": [
        st.Page(page_create_new_passport, title="Create Digital Passport"),
        st.Page(page_update_passport, title="Update Passport"),
        st.Page(page_transfer_ownership, title="Transfer Ownership"),
        st.Page(page_invalidate_passport, title="Invalidate Passport"),
        st.Page(page_audit_passport, title="Audit Passport"),
        st.Page(page_verify_passport, title="Verify Digital Passport"),
        st.Page(page_passport_history, title="View Passport History"),
    ],
    "User Management": [
        st.Page(page_users, title="Authorized Users"),
        st.Page(page_auditors, title="Authorized Auditors"),
    ],
    "My account": [
        st.Page(page_account, title="Account Status"),
    ],
}

pg = st.navigation(pages)
pg.run()
