// The player's side of the connection.
#pragma once

#include <steam/steamnetworkingsockets.h>

#include <string>

#include "net.hpp"

class Client {
public:
	~Client();
	bool connect(const std::string& ip);
	bool lost() const;  // did the server go away, or never answer?
	void send(const Input& input);
	bool receive(Snapshot& snapshot);  // true if there was a new one

private:
	ISteamNetworkingSockets* sockets = nullptr;
	HSteamNetConnection connection = 0;
};
