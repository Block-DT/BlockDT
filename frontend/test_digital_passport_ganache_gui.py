from web3 import Web3

from frontend.DigitalPassport import DigitalPassport, load_contract_data

# Changes on every ganache quickstart
owner_address = '0x291Cef8b01180374F4E516B8EC3ECaf2CE65B24A'
owner_private_key = '0xaccc61e8e8c1ef9c0a7db56b04d157687cf1bb3ebfebd4bd7ba0737423f91a7e'
contract_address = '0x382d32Ff97ACf37d2aA9e0F98D19b7E15f12BAEC'

ganache_url = f'http://127.0.0.1:7545'
w3 = Web3(Web3.HTTPProvider(ganache_url))

abi, bytecode = load_contract_data()
contract = w3.eth.contract(abi=abi, bytecode=bytecode)

dp = DigitalPassport(owner_address, owner_private_key, contract_address, ganache_url)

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
