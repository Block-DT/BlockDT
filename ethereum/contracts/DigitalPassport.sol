pragma solidity 0.8.19;

contract DigitalPassport {
    address internal owner;

    struct DigitalPassportVersion {
        address owner;      // Address of the owner
        bytes32 hash;       // Hash of the digital passport
        address[] auditors; // Addresses of auditors who have audited this version
    }

    struct CO2OfferStatus {
        address proposer;           // Address of the user who made the offer
        address recipient;          // Address of the intended recipient
        bool proposer_accepted;     // Has proposer accepted (final confirmation)
        bool recipient_accepted;    // Has recipient accepted
        uint256 proposal_timestamp; // When the offer was proposed
        uint256 acceptance_timestamp; // When first party accepted (for expiry calculation)
    }

    // ID of device (hash of public key, manufacturer and serial number) => list of all DigitalPassportVersions of that device
    mapping(bytes32 => DigitalPassportVersion[]) public devices;

    // Mapping: offer hash -> offer status
    mapping(bytes32 => CO2OfferStatus) public co2Offers;

    mapping(address => string) public auditors; // Names of certified auditors
    mapping(address => string) public users;    // Names of certified companies

    // Arrays to keep track of all auditor and user addresses, because mappings are not iterable.
    address[] public auditorList;
    address[] public userList;

    constructor() {
        owner = msg.sender;
    }

    modifier requireOwner() {
        require(owner == msg.sender, "Sender is not the contract owner.");
        _;
    }
    modifier requireAuditor() {
        require(bytes(auditors[msg.sender]).length > 0, "Sender is not an auditor.");
        _;
    }
    modifier requireUser() {
        require(bytes(users[msg.sender]).length > 0, "Sender is not a user.");
        _;
    }

    function addAuditor(address _auditor, string calldata _name) public requireOwner {
        require(bytes(_name).length > 0, "Name cannot be empty.");
        require(bytes(auditors[_auditor]).length == 0, "Address is already registered as an auditor.");
        auditors[_auditor] = _name;
        auditorList.push(_auditor);
    }

    function addUser(address _user, string calldata _name) public requireOwner {
        require(bytes(_name).length > 0, "Name cannot be empty.");
        require(bytes(users[_user]).length == 0, "Address is already registered as a user.");
        users[_user] = _name;
        userList.push(_user);
    }

    function addDigitalPassportVersion(bytes32 _deviceId, bytes32 _hash) public requireUser {
        DigitalPassportVersion[] storage versions = devices[_deviceId];
        require(
            versions.length == 0 || versions[versions.length - 1].owner == msg.sender,
            "Only the current owner can add a new version."
        );

        versions.push(DigitalPassportVersion({
            owner: msg.sender,
            hash: _hash,
            auditors: new address[](0)
        }));
    }

    function doAudit(bytes32 _deviceId, uint256 _index) public requireAuditor {
        require(_index < devices[_deviceId].length, "Digital passport version index out of bounds.");
        devices[_deviceId][_index].auditors.push(msg.sender);
    }

    function changeDeviceOwner(bytes32 _deviceId, address _newOwner) public {
        uint256 versionCount = devices[_deviceId].length;
        require(versionCount > 0, "No digital passport version exists for this device.");
        DigitalPassportVersion storage lastVersion = devices[_deviceId][versionCount - 1];
        require(lastVersion.owner == msg.sender, "Sender is not the owner of this device.");
        require(_newOwner != msg.sender, "Cannot transfer ownership to yourself.");
        require(bytes(users[_newOwner]).length > 0 || _newOwner == address(0), "New owner must be a registered user or zero address.");

        // Create new version with the new owner
        DigitalPassportVersion memory newVersion;
        newVersion.owner = _newOwner;
        newVersion.hash = lastVersion.hash;
        newVersion.auditors = new address[](0);

        devices[_deviceId].push(newVersion);
    }

    function getPassports(bytes32 _deviceId) public view returns (DigitalPassportVersion[] memory) {
        return devices[_deviceId];
    }

    // Returns list of user addresses and their names
    function getAllUsers() public view returns (address[] memory, string[] memory) {
        uint256 length = userList.length;
        string[] memory names = new string[](length);
        for (uint256 i = 0; i < length; i++) {
            names[i] = users[userList[i]];
        }
        return (userList, names);
    }

    // Returns list of auditor addresses and their names
    function getAllAuditors() public view returns (address[] memory, string[] memory) {
        uint256 length = auditorList.length;
        string[] memory names = new string[](length);
        for (uint256 i = 0; i < length; i++) {
            names[i] = auditors[auditorList[i]];
        }
        return (auditorList, names);
    }

    // Returns the contract owner address
    function getOwner() public view returns (address) {
        return owner;
    }

    // Propose a new CO2 offer (only users can propose offers)
    function proposeCO2Offer(bytes32 _offerHash, address _recipient) public requireUser {
        require(co2Offers[_offerHash].proposer == address(0), "CO2 offer already exists.");
        require(bytes(users[_recipient]).length > 0, "Recipient must be a registered user.");
        require(_recipient != msg.sender, "Cannot propose offer to yourself.");

        co2Offers[_offerHash] = CO2OfferStatus({
            proposer: msg.sender,
            recipient: _recipient,
            proposer_accepted: false,
            recipient_accepted: false,
            proposal_timestamp: block.timestamp,
            acceptance_timestamp: 0
        });
    }

    // Accept a CO2 offer (only recipient can accept first, then proposer can accept)
    function acceptCO2Offer(bytes32 _offerHash) public requireUser {
        CO2OfferStatus storage offer = co2Offers[_offerHash];
        require(offer.proposer != address(0), "CO2 offer does not exist.");
        require(!isOfferExpired(_offerHash), "CO2 offer has expired.");

        if (msg.sender == offer.recipient && !offer.recipient_accepted) {
            // Recipient accepting
            offer.recipient_accepted = true;
            if (offer.acceptance_timestamp == 0) {
                offer.acceptance_timestamp = block.timestamp;
            }
        } else if (msg.sender == offer.proposer && offer.recipient_accepted && !offer.proposer_accepted) {
            // Proposer accepting after recipient has accepted
            offer.proposer_accepted = true;
            if (offer.acceptance_timestamp == 0) {
                offer.acceptance_timestamp = block.timestamp;
            }
        } else {
            revert("Not authorized to accept this offer or offer already accepted.");
        }
    }

    // Get CO2 offer status
    function getCO2OfferStatus(bytes32 _offerHash) public view returns (
        address proposer,
        address recipient,
        bool proposer_accepted,
        bool recipient_accepted,
        uint256 proposal_timestamp,
        uint256 acceptance_timestamp,
        bool expired
    ) {
        CO2OfferStatus memory offer = co2Offers[_offerHash];
        return (
            offer.proposer,
            offer.recipient,
            offer.proposer_accepted,
            offer.recipient_accepted,
            offer.proposal_timestamp,
            offer.acceptance_timestamp,
            isOfferExpired(_offerHash)
        );
    }

    // Check if an offer is expired (both parties must accept within one week of each other)
    function isOfferExpired(bytes32 _offerHash) public view returns (bool) {
        CO2OfferStatus memory offer = co2Offers[_offerHash];

        // If no one has accepted yet, check if it's been more than one week since proposal
        if (offer.acceptance_timestamp == 0) {
            return block.timestamp > offer.proposal_timestamp + 1 weeks;
        }

        // If someone has accepted, check if it's been more than one week since first acceptance
        return block.timestamp > offer.acceptance_timestamp + 1 weeks;
    }

}
