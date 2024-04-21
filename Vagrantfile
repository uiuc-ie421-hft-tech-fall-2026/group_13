# -*- mode: ruby -*-
# vi: set ft=ruby :

Vagrant.configure("2") do |config|
  config.vm.box = "ubuntu/focal64"
  config.vm.hostname = "onetickDB"
  config.vm.network "forwarded_port", guest: 40001, host: 40001

  config.vm.provider "virtualbox" do |vb|
    vb.memory = "10000"
    vb.cpus = 2
	vb.customize ["modifyvm", :id, "--macaddress1", "5CA1AB1E0001" ]
  end
  
  config.vm.provision "shell", inline: <<-SHELL
    sudo apt-get update
    sudo apt-get install -y python3-pip
	pip install pandas
	pip install tqdm
  sudo apt-get install unzip
  pip install python-dotenv
  SHELL

  config.vm.provision "shell", inline: <<-SHELL
    g++ /vagrant/utils/logger.cpp /vagrant/parsers/IEX/src/decode_messages.cpp /vagrant/parsers/IEX/src/iex_parser.cpp -o /vagrant/parsers/IEX/src/iex_parser.out
    g++ /vagrant/utils/logger.cpp /vagrant/parsers/IEX/src/decode_messages.cpp /vagrant/parsers/IEX/src/iex_parser_split.cpp -o /vagrant/parsers/IEX/src/iex_parser_split.out
    chmod +x /vagrant/parsers/IEX/src/iex_parser.out
    chmod +x /vagrant/parsers/IEX/src/iex_parser_split.out
    chmod +x /vagrant/.env
    chmod +x /vagrant/utils/logger.sh
  SHELL


end
