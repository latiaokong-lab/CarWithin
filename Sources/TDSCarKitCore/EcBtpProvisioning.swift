// SPDX-License-Identifier: AGPL-3.0-only
// Adapted from MOTO-HUB EC-BTP build-net command semantics; see SOURCES.json.
// Copyright (C) 2026 Vincenzo Buonomano and the MOTO-HUB contributors.
import Foundation

/// Pure, opt-in preparation for a future CoreBluetooth adapter. Events are intentions, not I/O.
/// A single serial owner must provide timeouts, BLE write completion/MTU handling, and cancellation.
public struct EcBtpProvisioning {
    public enum State: Equatable {
        case idle, handshake, networkStatus, authorizationPending
        case needsNetwork, needsExistingNetwork, needsDifferentTopology, address, ready, failed, closed
    }
    public enum Event: Equatable {
        /// Contains raw protocol bytes (possibly a password); never include in diagnostic logs.
        case send(Data)
        case networkRequired(frequencyMHz: Int)
        case existingNetworkRequired
        case differentTopologyRequired(wifiDirect: Bool)
        case authorizationPending
        /// Only a same-subnet address hint. PXC negotiation must still verify the peer.
        case peerAddress(String)
        case rejected(String)
    }
    public private(set) var state: State = .idle
    private var local: UInt32?
    private var mask: UInt32?
    private var authorizationRetries = 0
    public init() {}

    /// Call only for the user's selected peripheral after discovering its actual GATT service.
    public mutating func begin(serviceUUID: String) throws -> [Event] {
        guard state == .idle else { throw EcBtpProtocol.Failure.unexpectedState }
        guard EcBtpProtocol.provisioningServices.contains(serviceUUID.lowercased()) else {
            throw EcBtpProtocol.Failure.unsupportedService
        }
        let packet = try EcBtpProtocol.clientInfo()
        state = .handshake
        return [.send(packet)]
    }

    public mutating func receive(_ frame: EcBtpProtocol.Frame) throws -> [Event] {
        guard ![.idle, .ready, .failed, .closed].contains(state) else { return [] }
        guard let object = EcBtpProtocol.object(frame) else { return [] }
        switch frame.command {
        case 0x30, 0x58:
            guard state == .handshake, let support = EcBtpProtocol.integer(object["supportFunction"]) else { return [] }
            guard support & 2 != 0 else { return reject("build-net unsupported") }
            state = .networkStatus
            return [.send(try EcBtpProtocol.requestBuildNet())]
        case 0x50:
            guard state == .networkStatus,
                  let status = EcBtpProtocol.integer(object["status"]) else { return [] }
            switch status {
            case -2: return reject("dashboard authorization refused")
            case -1:
                guard authorizationRetries < 3 else { return reject("authorization retry limit") }
                state = .authorizationPending; return [.authorizationPending]
            case 0: state = .needsExistingNetwork; return [.existingNetworkRequired]
            case 1:
                let device = object["carNetDeviceInfo"] as? [String: Any]
                state = .needsDifferentTopology
                return [.differentTopologyRequired(wifiDirect: EcBtpProtocol.integer(device?["mode"]) == 8)]
            case 2:
                state = .needsNetwork
                return [.networkRequired(frequencyMHz: EcBtpProtocol.integer(object["phoneApFrequency"]) ?? 0)]
            default: return reject("unknown build-net status")
            }
        case 0x53:
            guard state == .address, let local, let mask,
                  let interfaces = object["data"] as? [[String: Any]] else { return [] }
            for entry in interfaces {
                guard let text = entry["ip"] as? String, let ip = EcBtpProtocol.ipv4(text),
                      ip != local, ip & mask == local & mask,
                      ip & ~mask != 0, ip & ~mask != ~mask else { continue }
                state = .ready
                return [.send(try EcBtpProtocol.buildNetFinished()), .peerAddress(text)]
            }
            return []
        default: return []
        }
    }

    /// Caller schedules a delay; repeated inbound -1 frames alone never trigger writes.
    public mutating func retryAuthorization() throws -> [Event] {
        guard state == .authorizationPending else { throw EcBtpProtocol.Failure.unexpectedState }
        authorizationRetries += 1; state = .networkStatus
        return [.send(try EcBtpProtocol.requestBuildNet())]
    }

    /// localIP/netmask come from the real interface, never a guessed .1 gateway.
    public mutating func provideNetwork(ssid: String, password: String, localIP: String,
                                        netmask: String) throws -> [Event] {
        guard state == .needsNetwork else { throw EcBtpProtocol.Failure.unexpectedState }
        let network = try Self.network(localIP: localIP, netmask: netmask)
        let packet = try EcBtpProtocol.phoneAPInfo(ssid: ssid, password: password, localIP: localIP)
        local = network.0; mask = network.1; state = .address
        return [.send(packet)]
    }

    public mutating func useExistingNetwork(localIP: String, netmask: String) throws {
        guard state == .needsExistingNetwork else { throw EcBtpProtocol.Failure.unexpectedState }
        let network = try Self.network(localIP: localIP, netmask: netmask)
        local = network.0; mask = network.1; state = .address
    }

    public mutating func close() { state = .closed; local = nil; mask = nil }
    public mutating func timedOut() -> [Event] {
        guard ![.idle, .ready, .failed, .closed].contains(state) else { return [] }
        return reject("provisioning timeout")
    }
    private mutating func reject(_ reason: String) -> [Event] {
        state = .failed; local = nil; mask = nil; return [.rejected(reason)]
    }
    private static func network(localIP: String, netmask: String) throws -> (UInt32, UInt32) {
        // Parse mask separately: multicast-looking 255.x.x.x is valid for a mask, not a host.
        let octets = netmask.split(separator: ".", omittingEmptySubsequences: false)
        guard octets.count == 4, octets.allSatisfy({
            !$0.isEmpty && $0.allSatisfy({ $0 >= "0" && $0 <= "9" }) && UInt8($0) != nil
        }), let ip = EcBtpProtocol.ipv4(localIP) else { throw EcBtpProtocol.Failure.invalidNetwork }
        let mask = octets.reduce(UInt32(0)) { ($0 << 8) | UInt32(UInt8($1)!) }
        let host = ~mask
        guard mask != 0, host >= 3, host & (host &+ 1) == 0,
              ip & host != 0, ip & host != host else { throw EcBtpProtocol.Failure.invalidNetwork }
        return (ip, mask)
    }
}
