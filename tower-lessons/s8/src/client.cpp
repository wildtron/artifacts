#include "client.hpp"

#include <SDL3/SDL_log.h>

#include <cstring>

bool Client::connect(const std::string& ip) {
	SteamDatagramErrMsg error;
	if (!GameNetworkingSockets_Init(nullptr, error)) {
		SDL_Log("Network failed: %s", error);
		return false;
	}
	sockets = SteamNetworkingSockets();

	SteamNetworkingIPAddr address;
	if (!address.ParseString(ip.c_str())) {
		SDL_Log("Not an IP address: %s", ip.c_str());
		return false;
	}
	address.m_port = PORT;
	connection = sockets->ConnectByIPAddress(address, 0, nullptr);
	return connection != 0;
}

Client::~Client() {
	if (!sockets) return;
	// true = send the goodbye first, so the server frees our place right away
	sockets->CloseConnection(connection, 0, "bye", true);
	GameNetworkingSockets_Kill();
}

bool Client::lost() const {
	SteamNetConnectionInfo_t info;
	return !sockets->GetConnectionInfo(connection, &info) ||
	       info.m_eState == k_ESteamNetworkingConnectionState_ClosedByPeer ||
	       info.m_eState ==
	           k_ESteamNetworkingConnectionState_ProblemDetectedLocally;
}

void Client::send(const Input& input) {
	sockets->SendMessageToConnection(connection, &input, sizeof(input),
	                                 k_nSteamNetworkingSend_Unreliable, nullptr);
}

bool Client::receive(Snapshot& snapshot) {
	sockets->RunCallbacks();
	bool fresh = false;
	SteamNetworkingMessage_t* message = nullptr;
	// If several are waiting, the last one wins.
	while (sockets->ReceiveMessagesOnConnection(connection, &message, 1) == 1) {
		if (message->m_cbSize == sizeof(Snapshot)) {
			std::memcpy(&snapshot, message->m_pData, sizeof(Snapshot));
			fresh = snapshot.you >= 0 && snapshot.you < MAX_PLAYERS;
		}
		message->Release();
	}
	return fresh;
}
