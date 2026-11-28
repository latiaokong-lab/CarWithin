// SPDX-License-Identifier: AGPL-3.0-only
// Wire format adapted from vincenzobpt/MOTO-HUB EcBtpProtocol.kt and
// EcBtpNetProtocol.kt. See docs/kove450rr/SOURCES.json for the pinned revision.
// Copyright (C) 2026 Vincenzo Buonomano and the MOTO-HUB contributors.
import Foundation

/// Offline protocol building block. This type does not scan, connect, or write to Bluetooth.
public enum EcBtpProtocol {
    public static let maximumPayload = 251
    public static let provisioningServices = [
        "0000b360-d6d8-c7ec-bdf0-eab1bfc6bcbc",
        "0000b363-d6d8-c7ec-bdf0-eab1bfc6bcbc"
    ]
    public static let unsupportedService = "0000b364-d6d8-c7ec-bdf0-eab1bfc6bcbc"

    public struct Frame: Equatable {
        public let command: UInt8
        public let payload: Data
        public init(command: UInt8, payload: Data = Data()) {
            self.command = command; self.payload = payload
        }
    }

    public enum Failure: Error, Equatable {
        case payloadTooLong, invalidJSON, invalidNetwork, unsupportedService, unexpectedState
    }

    public static func build(_ frame: Frame) throws -> Data {
        guard frame.payload.count <= maximumPayload else { throw Failure.payloadTooLong }
        var bytes = [UInt8]([0x24, frame.command, UInt8(frame.payload.count + 4)])
        bytes.append(contentsOf: frame.payload)
        let checksum = bytes.reduce(UInt8(0), ^)
        bytes.append(contentsOf: [checksum, 0x0a])
        return Data(bytes)
    }

    public static func parse(_ data: Data) -> Frame? {
        let bytes = [UInt8](data)
        guard bytes.count >= 5, bytes[0] == 0x24, bytes.last == 0x0a,
              bytes[2] >= 4, Int(bytes[2]) + 1 == bytes.count,
              bytes.dropLast(2).reduce(UInt8(0), ^) == bytes[bytes.count - 2] else { return nil }
        return Frame(command: bytes[1], payload: Data(bytes[3..<(bytes.count - 2)]))
    }

    /// Length-driven: a newline or a valid-looking nested frame in the payload is not a delimiter.
    /// A corrupt length can defer recovery for at most 256 received bytes; reset on link timeout.
    public struct Stream {
        private var pending: [UInt8] = []
        public init() {}
        public var bufferedByteCount: Int { pending.count }
        public mutating func reset() { pending.removeAll(keepingCapacity: true) }
        public mutating func append(_ chunk: Data) -> [Frame] {
            var frames: [Frame] = []
            // Process incrementally so even a large/noisy notification cannot grow pending.
            for byte in chunk {
                pending.append(byte)
                while !pending.isEmpty {
                    guard pending[0] == 0x24 else { pending.removeFirst(); continue }
                    guard pending.count >= 3 else { break }
                    guard pending[2] >= 4 else { pending.removeFirst(); continue }
                    let size = Int(pending[2]) + 1
                    guard pending.count >= size else { break }
                    if let frame = EcBtpProtocol.parse(Data(pending.prefix(size))) {
                        frames.append(frame); pending.removeFirst(size)
                    } else { pending.removeFirst() }
                }
            }
            return frames
        }
    }

    public static func jsonFrame(command: UInt8, object: [String: Any]) throws -> Data {
        guard JSONSerialization.isValidJSONObject(object) else { throw Failure.invalidJSON }
        let data = try JSONSerialization.data(withJSONObject: object, options: [.sortedKeys])
        return try build(Frame(command: command, payload: data))
    }

    public static func clientInfo(phoneID: String = "CarWithin") throws -> Data {
        // 0 is the observed EC-BTP wire value. iOS acceptance is unverified.
        try jsonFrame(command: 0x30, object: ["phoneType": 0, "phoneID": phoneID])
    }
    public static func requestBuildNet() throws -> Data { try build(Frame(command: 0x50)) }
    public static func buildNetFinished() throws -> Data { try build(Frame(command: 0x51)) }

    /// No credentials are stored here or logged. Caller must supply an already available network.
    public static func phoneAPInfo(ssid: String, password: String, localIP: String) throws -> Data {
        guard !ssid.isEmpty, ssid.utf8.count <= 32, (8...63).contains(password.utf8.count),
              ipv4(localIP) != nil else { throw Failure.invalidNetwork }
        return try jsonFrame(command: 0x52, object: ["ssid": ssid, "pwd": password,
            "auth": "WPA2", "mac": "", "ip": localIP])
    }

    static func object(_ frame: Frame) -> [String: Any]? {
        (try? JSONSerialization.jsonObject(with: frame.payload)) as? [String: Any]
    }
    static func integer(_ value: Any?) -> Int? {
        // Reject JSON booleans, fractional values, and numeric strings.
        guard let number = value as? NSNumber,
              String(cString: number.objCType) != "c",
              number.doubleValue.isFinite,
              number.doubleValue >= Double(Int32.min), number.doubleValue <= Double(Int32.max),
              number.doubleValue.rounded(.towardZero) == number.doubleValue else { return nil }
        return number.intValue
    }
    static func ipv4(_ text: String) -> UInt32? {
        let parts = text.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 4 else { return nil }
        var result: UInt32 = 0
        for part in parts {
            guard !part.isEmpty, part.allSatisfy({ $0 >= "0" && $0 <= "9" }),
                  part.count == 1 || part.first != "0", let value = UInt8(part) else { return nil }
            result = (result << 8) | UInt32(value)
        }
        guard result >> 24 != 0, result >> 24 != 127, result < 0xe0000000,
              result & 0xffff0000 != 0xa9fe0000 else { return nil }
        return result
    }
}
