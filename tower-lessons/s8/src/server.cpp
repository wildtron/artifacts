// The tower's server. It has no window: it owns the game and tells everyone
// what happened. Run it with: ./build/debug/tower_server [seed]
#include <steam/isteamnetworkingutils.h>
#include <steam/steamnetworkingsockets.h>

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>

#include "net.hpp"

static ISteamNetworkingSockets* sockets = nullptr;
static HSteamNetConnection connections[MAX_PLAYERS] = {};  // 0 = free place
static Input inputs[MAX_PLAYERS];
static Game game;

//@ changed
static int find_player(HSteamNetConnection connection) {
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		if (connections[id] == connection) return id;
	}
	return -1;
}

// The library calls this when someone knocks, or when someone is gone.
static void on_change(SteamNetConnectionStatusChangedCallback_t* change) {
	const HSteamNetConnection connection = change->m_hConn;

	switch (change->m_info.m_eState) {
		case k_ESteamNetworkingConnectionState_Connecting: {
			const int id = find_player(0);  // 0 finds a free place
			if (id < 0 || sockets->AcceptConnection(connection) != k_EResultOK) {
				sockets->CloseConnection(connection, 0, "full", false);
				break;
			}
			connections[id] = connection;
			inputs[id] = Input{};
			join(game, id);
			std::printf("player %d joined\n", id);
			break;
		}
		case k_ESteamNetworkingConnectionState_ClosedByPeer:
		case k_ESteamNetworkingConnectionState_ProblemDetectedLocally: {
			const int id = find_player(connection);
			if (id >= 0) {
				connections[id] = 0;
				game.players[id].here = false;
				std::printf("player %d left\n", id);
			}
			sockets->CloseConnection(connection, 0, nullptr, false);
			break;
		}
		default:
			break;
	}
}
//@ /changed

//@ receive
// Anyone can send us anything, so check a message before using it.
static void read_inputs() {
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		if (!connections[id]) continue;

		SteamNetworkingMessage_t* message = nullptr;
		while (sockets->ReceiveMessagesOnConnection(connections[id], &message,
		                                            1) == 1) {
			// Only move is worth checking; step() already limits its length.
			glm::vec2 move;
			if (message->m_cbSize == sizeof(Input)) {
				const char* bytes = static_cast<const char*>(message->m_pData);
				std::memcpy(&move, bytes + offsetof(Input, move), sizeof(move));
				if (std::isfinite(move.x) && std::isfinite(move.y)) {
					inputs[id].move = glm::clamp(move, -1.0f, 1.0f);
					inputs[id].attack = bytes[offsetof(Input, attack)] != 0;
				}
			}
			message->Release();
		}
	}
}
//@ /receive

//@ send
static void send_snapshots() {
	Snapshot snapshot;
	snapshot.seed = game.seed;
	snapshot.number = game.number;
	snapshot.boss = game.boss;
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		snapshot.players[id] = game.players[id];
	}

	for (int id = 0; id < MAX_PLAYERS; ++id) {
		if (!connections[id]) continue;
		snapshot.you = id;
		// Unreliable: if one gets lost, the next is only 33 ms away.
		sockets->SendMessageToConnection(connections[id], &snapshot,
		                                 sizeof(snapshot),
		                                 k_nSteamNetworkingSend_Unreliable, nullptr);
	}
}
//@ /send

//@ main
int main(int argc, char* argv[]) {
	std::setvbuf(stdout, nullptr, _IOLBF, 0);  // show each line at once

	SteamDatagramErrMsg error;
	if (!GameNetworkingSockets_Init(nullptr, error)) {
		std::printf("network failed: %s\n", error);
		return 1;
	}
	sockets = SteamNetworkingSockets();

	SteamNetworkingIPAddr address;
	address.Clear();  // any address of this computer
	address.m_port = PORT;
	SteamNetworkingConfigValue_t option;
	option.SetPtr(k_ESteamNetworkingConfig_Callback_ConnectionStatusChanged,
	              reinterpret_cast<void*>(on_change));
	if (sockets->CreateListenSocketIP(address, 1, &option) ==
	    k_HSteamListenSocket_Invalid) {
		std::printf("port %d is taken: is a server already running?\n", PORT);
		return 1;
	}

	const uint32_t seed =
	    argc > 1 ? static_cast<uint32_t>(std::strtoul(argv[1], nullptr, 10)) : 1;
	start_floor(game, seed, 1);
	std::printf("tower %u is open on port %d. Ctrl+C stops it.\n", seed, PORT);

	using Clock = std::chrono::steady_clock;
	const auto tick = std::chrono::duration_cast<Clock::duration>(
	    std::chrono::duration<float>(TICK));
	auto next = Clock::now();
	while (true) {
		sockets->RunCallbacks();
		read_inputs();
		step(game, inputs);
		send_snapshots();

		next += tick;
		std::this_thread::sleep_until(next);
	}
}
//@ /main
