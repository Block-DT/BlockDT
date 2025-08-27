const DigitalPassport = artifacts.require("DigitalPassport");
module.exports = function(_deployer) {
  // Use deployer to state migration tasks.
  _deployer.deploy(DigitalPassport);
};
