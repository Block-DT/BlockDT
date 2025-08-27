from web3 import Web3

from frontend.DigitalPassport import DigitalPassport, load_contract_data

owner_address = '0xF695a4651a22F65c1e3A940e6626f1cf10D6E009'
owner_private_key = '0x5fcfbd46cefd0b8de0c0ad7371b5c1b715217354ad696a8873d9d6369a751b7d'
ganache_url = f'http://127.0.0.1:7545'
w3 = Web3(Web3.HTTPProvider(ganache_url))

abi, bytecode = load_contract_data()
contract = w3.eth.contract(abi=abi, bytecode=bytecode)

tx = contract.constructor().build_transaction({
    'from': owner_address,
    'gas': 6000000,
    'gasPrice': w3.to_wei('20', 'gwei'),
    'nonce': w3.eth.get_transaction_count(owner_address),
})

signed_tx = w3.eth.account.sign_transaction(tx, owner_private_key)
tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

dp = DigitalPassport(owner_address, owner_private_key, receipt.contractAddress, ganache_url)

# Tests

zero_sender = '0x0000000000000000000000000000000000000000'

# Hash of public key + manufacturer + serial number
device_id = "0x4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865"

dp_hash_1 = "0x0000000000000000000000000000000000000000000000000000000000000001"
dp_hash_2 = "0x0000000000000000000000000000000000000000000000000000000000000002"

# Run once!
dp.add_user(owner_address, "test user")
print(dp.get_all_users())
dp.add_digital_passport_version(device_id, dp_hash_1)
dp.add_auditor(owner_address, "test_auditor")
dp.do_audit(device_id, 0)
dp.change_device_owner(device_id, zero_sender)
print("Smart contract test")
import json

print(json.dumps(dp.get_passports(device_id), sort_keys=True, indent=4, default=str))

print("Try to change owner after passport has been invalidated (this should fail)")
dp.add_digital_passport_version(device_id, dp_hash_2)
print(json.dumps(dp.get_passports(device_id), sort_keys=True, indent=4, default=str))
