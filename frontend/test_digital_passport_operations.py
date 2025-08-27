import hashlib
import subprocess
import time
import unittest
from datetime import datetime

import psutil
from web3 import Web3

from DigitalPassport import DigitalPassport, load_contract_data, DigitalPassportException
from digital_passport_operations import (
    create_digital_passport,
    verify_from_blockchain,
    verify_complete_passport,
    submit_to_blockchain,
    CO2Offer,
    ProductionStep,
    create_co2_offer,
    propose_co2_offer_to_blockchain,
    accept_co2_offer_on_blockchain,
    verify_co2_offer_from_blockchain,
    get_co2_offer_status_from_blockchain,
    verify_co2_offer_passports
)


class TestDigitalPassportOperations(unittest.TestCase):
    @classmethod
    def setUp(cls):
        """Set up Ganache and deploy contract once for all tests."""
        cls.test_port = 8546
        cls.ganache_url = f'http://127.0.0.1:{cls.test_port}'

        # Test accounts - derived from mnemonic: "grass august mix talk input anchor curve opera pepper burden picture soccer"
        # Account 0 - Contract owner/admin
        cls.owner_address = '0xF695a4651a22F65c1e3A940e6626f1cf10D6E009'
        cls.owner_private_key = '0x5fcfbd46cefd0b8de0c0ad7371b5c1b715217354ad696a8873d9d6369a751b7d'

        # Account 1 - Auditor account
        cls.auditor_address = '0x438A064c525aE33fE9414DC1631d285b9762Ee60'
        cls.auditor_private_key = '0xa68e02cc3c99888fcdd8b2683b4a2d14cf30bb384b355737fd26305fc9043e1a'

        # Account 2 - Regular user account  
        cls.user_address = '0x81BA12e1B6a148DB79315db13F3928Ad1B7070a9'
        cls.user_private_key = '0x9801038243ef16da716bc681b4284714851f5547ffb53f8317d349654d45b883'

        # Account 3 - Non-registered account (for permission testing)
        cls.non_registered_address = '0xcfcc0E3BaEF77dd7823CF34058d1eA6b346E6971'
        cls.non_registered_private_key = '0xbc18d8085da5659185f3026fa2963e913359fb6d8e27a82febfd1ce5202992cd'

        # Start Ganache
        cls.ganache_process = cls._start_ganache(cls.test_port)

        # Connect to Ganache
        cls.w3 = Web3(Web3.HTTPProvider(cls.ganache_url))

        # Wait for connection
        for _ in range(10):
            if cls.w3.is_connected():
                break
            time.sleep(0.1)

        if not cls.w3.is_connected():
            raise Exception("Failed to connect to Ganache")
        # Deploy contract
        cls.contract_address = cls._deploy_contract(cls.w3, cls.owner_address, cls.owner_private_key)

        # Initialize DigitalPassport interface
        cls.dp = DigitalPassport(
            wallet_address=cls.owner_address,
            private_key=cls.owner_private_key,
            contract_address=cls.contract_address,
            ganache_url=cls.ganache_url
        )

    @classmethod
    def tearDown(cls):
        """Stop Ganache after all tests."""
        if hasattr(cls, 'ganache_process') and cls.ganache_process:
            cls.ganache_process.terminate()
            cls.ganache_process.wait()

    @staticmethod
    def _start_ganache(port=8545):
        mnemonic = "grass august mix talk input anchor curve opera pepper burden picture soccer"

        def should_kill(proc):
            cmdline = proc.cmdline()
            if (
                    len(cmdline) >= 2
                    and "node" in cmdline[0]
                    and "ganache-cli" in cmdline[1]
                    and mnemonic in cmdline
            ):
                return True
            return False

        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            if should_kill(proc):
                proc.kill()
        ganache_process = subprocess.Popen([
            'ganache-cli',
            '--mnemonic', mnemonic,
            '--accounts', '10',
            '--host', '127.0.0.1',
            '--port', str(port),
            '--gasLimit', '10000000',
            '--quiet'
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        return ganache_process

    @staticmethod
    def _deploy_contract(w3, account_address, private_key):
        """Deploy the DigitalPassport contract."""
        abi, bytecode = load_contract_data()
        contract = w3.eth.contract(abi=abi, bytecode=bytecode)

        tx = contract.constructor().build_transaction({
            'from': account_address,
            'gas': 6000000,
            'gasPrice': w3.to_wei('20', 'gwei'),
            'nonce': w3.eth.get_transaction_count(account_address),
        })

        signed_tx = w3.eth.account.sign_transaction(tx, private_key)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

        return receipt.contractAddress

    def test_simple(self):

        zero_sender = '0x0000000000000000000000000000000000000000'

        # Hash of public key + manufacturer + serial number
        device_id = "0x4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865"

        dp_hash_1 = "0x0000000000000000000000000000000000000000000000000000000000000001"
        dp_hash_2 = "0x0000000000000000000000000000000000000000000000000000000000000002"

        self.dp.add_user(self.owner_address, "test user")
        print(self.dp.get_all_users())
        self.dp.add_digital_passport_version(device_id, dp_hash_1)
        self.dp.add_auditor(self.owner_address, "test_auditor")
        self.dp.do_audit(device_id, 0)
        self.dp.change_device_owner(device_id, zero_sender)
        with self.assertRaises(DigitalPassportException):
            self.dp.add_digital_passport_version(device_id, dp_hash_2)

    def test_submit_and_verify_passport(self):
        """Test submitting a passport to blockchain and verifying it."""
        # Create passport data
        manufacturer = "Test Company Inc."
        serial_number = "123"
        public_key = "123"

        nameplate_data = {
            "manufacturer": manufacturer,
            "product_name": "Test Device 002",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "1.0"
        }

        # Create digital passport
        subjsons = {"nameplate": nameplate_data}
        package, final_hash = create_digital_passport(subjsons)

        # Generate device ID
        device_id_input = f"{public_key}{manufacturer}{serial_number}"
        device_id = "0x" + hashlib.sha256(device_id_input.encode()).hexdigest()

        # Submit and verify before being user should fail
        with self.assertRaises(DigitalPassportException):
            submit_to_blockchain(self.dp, device_id, final_hash)

        self.dp.add_user(self.owner_address, "Contract Owner")

        submit_to_blockchain(self.dp, device_id, final_hash)
        is_verified = verify_from_blockchain(self.dp, device_id, final_hash)
        self.assertTrue(is_verified)

        is_verified = verify_from_blockchain(self.dp, device_id,
                                             "0000000000000000000000000000000000000000000000000000000000000000")
        self.assertFalse(is_verified)

        is_verified = verify_from_blockchain(self.dp,
                                             "0x0000000000000000000000000000000000000000000000000000000000000000",
                                             final_hash)
        self.assertFalse(is_verified)

        # Full verify
        verification_result = verify_complete_passport(self.dp, device_id, package)
        self.assertEqual(verification_result["overall_status"], "full")
        self.assertTrue(verification_result["blockchain_verified"])

        # Partial verify
        del package["subjsons"][0]
        verification_result = verify_complete_passport(self.dp, device_id, package)
        self.assertEqual(verification_result["overall_status"], "partial")
        self.assertTrue(verification_result["blockchain_verified"])

        # Test adding another version
        updated_nameplate_data = {
            "manufacturer": manufacturer,
            "product_name": "Test Device 002",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "2.0"
        }

        # Create new version
        subjsons_v2 = {"nameplate": updated_nameplate_data}
        package_v2, final_hash_v2 = create_digital_passport(subjsons_v2)

        # Submit version 2
        submit_to_blockchain(self.dp, device_id, final_hash_v2)

        # Verify new version
        is_verified_v2 = verify_from_blockchain(self.dp, device_id, final_hash_v2)
        self.assertTrue(is_verified_v2)

        # Test passport history
        passport_history = self.dp.get_passports(device_id)
        self.assertEqual(len(passport_history), 2)

        hashes_in_history = [passport[1] for passport in passport_history]

        self.assertEqual(final_hash, hashes_in_history[0].hex())
        self.assertEqual(final_hash_v2, hashes_in_history[1].hex())

    def test_functionality(self):
        """Test doAudit and changeDeviceOwner functionality."""
        # Create passport for testing
        manufacturer = "Test Company"
        serial_number = "456"
        public_key = "456"

        nameplate_data = {
            "manufacturer": manufacturer,
            "product_name": "Audit Test Device",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "1.0"
        }

        subjsons = {"nameplate": nameplate_data}
        package, final_hash = create_digital_passport(subjsons)

        # Generate device ID
        device_id_input = f"{public_key}{manufacturer}{serial_number}"
        device_id = "0x" + hashlib.sha256(device_id_input.encode()).hexdigest()

        # Submit passport
        self.dp.add_user(self.owner_address, "Test User")
        submit_to_blockchain(self.dp, device_id, final_hash)

        # Test doAudit - first need to add auditor
        self.dp.add_auditor(self.auditor_address, "Test Auditor")

        # Create DigitalPassport instance for auditor
        dp_auditor = DigitalPassport(
            wallet_address=self.auditor_address,
            private_key=self.auditor_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        # Perform audit
        dp_auditor.do_audit(device_id, 0)

        # Verify audit worked by checking auditors list
        passport_history = self.dp.get_passports(device_id)
        # First version should now have the auditor in its auditors list
        auditors_list = passport_history[0][2]  # (owner, hash, auditors)
        self.assertIn(self.auditor_address, auditors_list)

        # Test changeDeviceOwner
        # First, test that changing ownership to non-registered user should fail
        with self.assertRaises(DigitalPassportException):
            self.dp.change_device_owner(device_id, self.non_registered_address)

        # Register the user first before changing ownership
        self.dp.add_user(self.user_address, "New Owner")

        # Now change device owner to registered user
        self.dp.change_device_owner(device_id, self.user_address)

        # Create new version as new owner
        updated_data = {
            "manufacturer": manufacturer,
            "product_name": "Audit Test Device - New Owner",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "3.0"
        }

        subjsons_new = {"nameplate": updated_data}
        package_new, final_hash_new = create_digital_passport(subjsons_new)

        # New owner should be able to add version
        dp_new_owner = DigitalPassport(
            wallet_address=self.user_address,
            private_key=self.user_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        dp_new_owner.add_digital_passport_version(device_id, "0x" + final_hash_new)

        # Test that the old owner can't add new versions anymore
        # Create another version
        another_version_data = {
            "manufacturer": manufacturer,
            "product_name": "Audit Test Device - Should Fail",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "4.0"
        }

        subjsons_fail = {"nameplate": another_version_data}
        package_fail, final_hash_fail = create_digital_passport(subjsons_fail)

        # Old owner should NOT be able to add version
        with self.assertRaises(DigitalPassportException):
            self.dp.add_digital_passport_version(device_id, "0x" + final_hash_fail)

        # Verify the 2 versions with get_passports
        final_passport_history = self.dp.get_passports(device_id)
        self.assertEqual(len(final_passport_history), 3)

        # Check both versions
        hashes_in_history = [passport[1] for passport in final_passport_history]
        self.assertEqual(final_hash, hashes_in_history[0].hex())
        self.assertEqual(final_hash, hashes_in_history[1].hex())
        self.assertEqual(final_hash_new, hashes_in_history[2].hex())

        # Check owners - first should be original owner, second should be new owner
        owners_in_history = [passport[0] for passport in final_passport_history]
        self.assertEqual(self.owner_address.lower(), owners_in_history[0].lower())
        self.assertEqual(self.user_address.lower(), owners_in_history[1].lower())
        self.assertEqual(self.user_address.lower(), owners_in_history[2].lower())

    def test_users(self):
        """Test user and auditor management functionality."""
        # Test addUser
        self.dp.add_user(self.user_address, "Regular User")

        # Check if user was added
        all_users = self.dp.get_all_users()
        user_addresses = [user[0] for user in all_users]
        self.assertIn(self.user_address, user_addresses)

        # Test addAuditor
        self.dp.add_auditor(self.auditor_address, "Test Auditor")

        # Check if auditor was added
        all_auditors = self.dp.get_all_auditors()
        auditor_addresses = [auditor[0] for auditor in all_auditors]
        self.assertIn(self.auditor_address, auditor_addresses)

        # Test role-based access (requireOwner, requireAuditor, requireUser)
        # Create a passport to test with
        manufacturer = "Role Test Company"
        serial_number = "789"
        public_key = "789"

        nameplate_data = {
            "manufacturer": manufacturer,
            "product_name": "Role Test Device",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "1.0"
        }

        subjsons = {"nameplate": nameplate_data}
        package, final_hash = create_digital_passport(subjsons)

        # Generate device ID
        device_id_input = f"{public_key}{manufacturer}{serial_number}"
        device_id = "0x" + hashlib.sha256(device_id_input.encode()).hexdigest()

        # Test that non-user cannot perform user operations
        dp_non_user = DigitalPassport(
            wallet_address=self.non_registered_address,
            private_key=self.non_registered_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        # This should fail as non_user is not registered
        with self.assertRaises(Exception):
            dp_non_user.add_digital_passport_version(device_id, final_hash)

        # Submit passport as owner
        self.dp.add_user(self.owner_address, "Owner")
        submit_to_blockchain(self.dp, device_id, final_hash)

        # Test that auditor can perform audit
        dp_auditor = DigitalPassport(
            wallet_address=self.auditor_address,
            private_key=self.auditor_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        with self.assertRaises(DigitalPassportException):
            dp_non_user.do_audit(device_id, 0)

        dp_auditor.do_audit(device_id, 0)

        # Test owner-only functions
        # Only contract owner should be able to add users/auditors
        dp_regular_user = DigitalPassport(
            wallet_address=self.user_address,
            private_key=self.user_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        # This should fail as regular user is not contract owner
        with self.assertRaises(DigitalPassportException):
            dp_regular_user.add_user(self.non_registered_address, "Should Fail")
        with self.assertRaises(DigitalPassportException):
            dp_regular_user.add_auditor(self.non_registered_address, "Should Fail")

    def test_co2_offer(self):
        """Test comprehensive CO2 offer functionality."""
        # Setup: Add users for testing
        self.dp.add_user(self.owner_address, "CO2 Test Owner")
        self.dp.add_user(self.user_address, "CO2 Test User")

        # Create DigitalPassport instance for second user
        dp_user = DigitalPassport(
            wallet_address=self.user_address,
            private_key=self.user_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        # CO2 offer creation and hash calculation
        # Create sample passport data for production step
        manufacturer = "Green Machine Co"
        serial_number = "GM001"
        public_key = "green_key"

        nameplate_data = {
            "manufacturer": manufacturer,
            "product_name": "Eco-Friendly Machine",
            "serial_number": serial_number,
            "manufacturing_date": datetime.now().isoformat(),
            "version": "1.0"
        }

        # Create CO2 emissions data
        co2_data = {
            "co2eq": 1,
            "reference_value": "kg",
            "quantity": 1,
            "calculation_method": "GHG Protocol"
        }

        # Create passport with CO2 data
        subjsons = {
            "nameplate": nameplate_data,
            "co2": co2_data
        }
        passport_package, passport_hash = create_digital_passport(subjsons)

        # Submit passport to blockchain
        device_id_input = f"{public_key}{manufacturer}{serial_number}"
        device_id = "0x" + hashlib.sha256(device_id_input.encode()).hexdigest()
        submit_to_blockchain(self.dp, device_id, passport_hash)

        # Create production step with passport data
        production_step = ProductionStep(
            name="Processing",
            passport_data=passport_package,
            co2eq=1,
            reference_value="kg",
            quantity=1,
            calculation_method="GHG Protocol",
            device_id=device_id
        )

        # Create CO2 offer
        co2_offer = CO2Offer(
            name="Green Production Offer",
            from_company="Green Machine Co",
            to_company="Eco Buyer Ltd",
            date=datetime.now().isoformat(),
            product_name="Eco Product",
            product_count=100,
            production_steps=[production_step],
            nonce=""
        )

        # Test offer creation and hash calculation
        offer_dict, offer_hash = create_co2_offer(co2_offer)

        # Verify offer structure
        self.assertIn("name", offer_dict)
        self.assertIn("from", offer_dict)
        self.assertIn("to", offer_dict)
        self.assertIn("production_steps", offer_dict)
        self.assertEqual(len(offer_dict["production_steps"]), 1)
        self.assertEqual(offer_dict["production_steps"][0]["name"], "Processing")
        self.assertEqual(len(offer_hash), 64)

        # Propose CO2 offer to blockchain
        # Should fail if not user
        dp_non_user = DigitalPassport(
            wallet_address=self.non_registered_address,
            private_key=self.non_registered_private_key,
            contract_address=self.contract_address,
            ganache_url=self.ganache_url
        )

        with self.assertRaises(DigitalPassportException):
            propose_co2_offer_to_blockchain(dp_non_user, offer_hash, self.user_address)

        # Should fail if recipient is not a user
        with self.assertRaises(DigitalPassportException):
            propose_co2_offer_to_blockchain(self.dp, offer_hash, self.non_registered_address)

        # Should fail if proposing to self
        with self.assertRaises(DigitalPassportException):
            propose_co2_offer_to_blockchain(self.dp, offer_hash, self.owner_address)

        # Should succeed with valid parameters
        propose_co2_offer_to_blockchain(self.dp, offer_hash, self.user_address)

        # Verify CO2 offer exists on blockchain
        self.assertTrue(verify_co2_offer_from_blockchain(self.dp, offer_hash))
        self.assertFalse(verify_co2_offer_from_blockchain(self.dp, "nonexistent_hash"))

        # Get CO2 offer status
        status = get_co2_offer_status_from_blockchain(self.dp, offer_hash)
        self.assertEqual(status["proposer"].lower(), self.owner_address.lower())
        self.assertEqual(status["recipient"].lower(), self.user_address.lower())
        self.assertFalse(status["proposer_accepted"])
        self.assertFalse(status["recipient_accepted"])
        self.assertFalse(status["fully_accepted"])
        self.assertFalse(status["expired"])

        # Accept CO2 offer - recipient accepts first
        # Non-user should not be able to accept
        with self.assertRaises(DigitalPassportException):
            accept_co2_offer_on_blockchain(dp_non_user, offer_hash)

        # Proposer should not be able to accept first
        with self.assertRaises(DigitalPassportException):
            accept_co2_offer_on_blockchain(self.dp, offer_hash)

        # Recipient accepts
        accept_co2_offer_on_blockchain(dp_user, offer_hash)

        # Check status after recipient acceptance
        status = get_co2_offer_status_from_blockchain(self.dp, offer_hash)
        self.assertFalse(status["proposer_accepted"])
        self.assertTrue(status["recipient_accepted"])
        self.assertFalse(status["fully_accepted"])
        self.assertGreater(status["acceptance_timestamp"], 0)

        # Recipient should not be able to accept again
        with self.assertRaises(DigitalPassportException):
            accept_co2_offer_on_blockchain(dp_user, offer_hash)

        # Proposer accepts
        accept_co2_offer_on_blockchain(self.dp, offer_hash)

        # Check final status
        status = get_co2_offer_status_from_blockchain(self.dp, offer_hash)
        self.assertTrue(status["proposer_accepted"])
        self.assertTrue(status["recipient_accepted"])
        self.assertTrue(status["fully_accepted"])
        self.assertFalse(status["expired"])

        # Verify CO2 offer passport verification
        verification_result = verify_co2_offer_passports(self.dp, offer_dict)
        self.assertTrue(verification_result["all_valid"])
        self.assertEqual(len(verification_result["steps"]), 1)
        self.assertTrue(verification_result["steps"][0]["passport_verified"])

        # Test duplicate offer
        with self.assertRaises(DigitalPassportException):
            propose_co2_offer_to_blockchain(self.dp, offer_hash, self.user_address)

        self.assertTrue(verification_result["steps"][0]["emissions_plausible"])
        self.assertEqual(verification_result["emissions_total"], 1.0)


if __name__ == "__main__":
    unittest.main()
