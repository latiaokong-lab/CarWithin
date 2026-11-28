import Foundation

private enum TestFailure: Error { case assertion(String) }
private func check(_ condition: @autoclosure () throws -> Bool, _ message: String) throws {
    if try !condition() { throw TestFailure.assertion(message) }
}
private func response(_ command: UInt8, _ object: [String: Any]) throws -> EcBtpProtocol.Frame {
    let data = try EcBtpProtocol.jsonFrame(command: command, object: object)
    return EcBtpProtocol.parse(data)!
}
private func rejects(_ body: () throws -> Void) throws {
    do { try body() } catch { return }
    throw TestFailure.assertion("expected rejection")
}

@main struct KoveEcBtpSmoke {
    static func main() throws {
        // Literal fixtures, independently calculable from the upstream frame specification.
        let request = Data([0x24, 0x50, 0x04, 0x70, 0x0a])
        try check(EcBtpProtocol.requestBuildNet() == request, "request wire fixture")
        try check(EcBtpProtocol.buildNetFinished() == Data([0x24, 0x51, 0x04, 0x71, 0x0a]), "finish fixture")
        let frame = EcBtpProtocol.Frame(command: 0x53, payload: Data([0x0a, 0x24, 0x50, 4, 0x70, 0x0a]))
        let encoded = try EcBtpProtocol.build(frame)
        for split in 0...encoded.count {
            var stream = EcBtpProtocol.Stream()
            let a = stream.append(Data(encoded.prefix(split)))
            let b = stream.append(Data(encoded.dropFirst(split)))
            try check(a + b == [frame], "every notification split, including nested frame bytes")
            try check(stream.bufferedByteCount == 0, "no residual bytes")
        }
        var stream = EcBtpProtocol.Stream()
        try check(stream.append(Data([0x7f, 0x0a]) + encoded + request).map(\.command) == [0x53, 0x50], "noise and coalescing")
        var corrupt = [UInt8](request); corrupt[3] ^= 1
        try check(EcBtpProtocol.parse(Data(corrupt)) == nil, "checksum rejection")
        try check(EcBtpProtocol.parse(request + Data([0])) == nil, "trailing bytes rejected")
        try check(EcBtpProtocol.parse(Data([0x24, 0x50, 3, 0, 0x0a])) == nil, "invalid length")
        _ = stream.append(Data(repeating: 0x24, count: 100_000))
        try check(stream.bufferedByteCount < 256, "bounded noise buffer")
        stream.reset()
        try check(stream.append(request).count == 1, "timeout reset recovery")
        let largest = try EcBtpProtocol.build(.init(command: 0x53, payload: Data(repeating: 1, count: 251)))
        try check(largest.count == 256 && EcBtpProtocol.parse(largest)?.payload.count == 251, "maximum frame")
        try rejects { _ = try EcBtpProtocol.build(.init(command: 1, payload: Data(count: 252))) }
        try rejects { _ = try EcBtpProtocol.phoneAPInfo(ssid: "n", password: "short", localIP: "192.168.1.1") }
        try rejects { _ = try EcBtpProtocol.phoneAPInfo(ssid: String(repeating: "车", count: 11), password: "12345678", localIP: "192.168.1.1") }
        for address in ["0.0.0.0", "127.0.0.1", "224.0.0.1", "169.254.1.1", "192.168.01.1", "192.168.1.256"] {
            try rejects { _ = try EcBtpProtocol.phoneAPInfo(ssid: "n", password: "12345678", localIP: address) }
        }

        var flow = EcBtpProvisioning()
        try rejects { _ = try flow.begin(serviceUUID: "ffe0") }
        try rejects { _ = try flow.begin(serviceUUID: EcBtpProtocol.unsupportedService) }
        try check(flow.state == .idle, "unsupported services never start")
        let opening = try flow.begin(serviceUUID: EcBtpProtocol.provisioningServices[0])
        try check(opening.count == 1 && flow.state == .handshake, "explicit start")
        try check(flow.receive(try response(0x50, ["status": 2])).isEmpty, "out of order status ignored")
        try check(flow.receive(try response(0x58, ["supportFunction": true])).isEmpty, "boolean not feature bitmap")
        try check(flow.receive(try response(0x58, ["supportFunction": 2.5])).isEmpty, "fraction not bitmap")
        let hello = try response(0x58, ["supportFunction": 2, "modelid": "unknown"])
        try check(flow.receive(hello) == [.send(request)], "build-net only after support bit")
        try check(flow.receive(hello).isEmpty, "duplicate hello does not resend")
        try check(flow.receive(try response(0x50, ["status": 2, "phoneApFrequency": 2437])) == [.networkRequired(frequencyMHz: 2437)], "needs manual network")
        try rejects { _ = try flow.provideNetwork(ssid: "test", password: "12345678", localIP: "192.168.1.2", netmask: "255.0.255.0") }
        try check(flow.state == .needsNetwork, "bad configuration is retryable")
        let announcement = try flow.provideNetwork(ssid: "test", password: "12345678", localIP: "192.168.1.1", netmask: "255.255.255.0")
        try check(announcement.count == 1 && flow.state == .address, "AP info send intention")
        let wrong = try response(0x53, ["data": [["ip": "192.168.2.10"], ["ip": "192.168.1.1"], ["ip": "192.168.1.255"]]])
        try check(flow.receive(wrong).isEmpty, "foreign subnet, self, broadcast ignored")
        let found = try flow.receive(response(0x53, ["data": [["ip": "192.168.1.10"]]]))
        try check(found == [.send(EcBtpProtocol.buildNetFinished()), .peerAddress("192.168.1.10")], "same-subnet hint only")
        try check(flow.state == .ready && flow.receive(hello).isEmpty, "ready is terminal")
        flow.close()
        try check(flow.state == .closed && flow.receive(hello).isEmpty, "cancel suppresses callbacks")

        for status in [-2, 77, 1, 0, -1] {
            var other = EcBtpProvisioning()
            _ = try other.begin(serviceUUID: EcBtpProtocol.provisioningServices[1])
            _ = try other.receive(hello)
            _ = try other.receive(response(0x50, ["status": status]))
            if status == -1 {
                for _ in 0..<3 {
                    _ = try other.retryAuthorization()
                    _ = try other.receive(response(0x50, ["status": -1]))
                }
                try check(other.state == .failed, "bounded authorization retries")
            } else if status == 0 {
                try other.useExistingNetwork(localIP: "172.20.10.1", netmask: "255.255.255.240")
                try check(other.state == .address, "existing /28 network")
            } else if status == 1 { try check(other.state == .needsDifferentTopology, "do not assume phone hosts") }
            else { try check(other.state == .failed, "explicit refusal or unknown status stops") }
        }
        var expired = EcBtpProvisioning()
        _ = try expired.begin(serviceUUID: EcBtpProtocol.provisioningServices[0])
        try check(expired.timedOut() == [.rejected("provisioning timeout")], "timeout")
        try check(expired.receive(hello).isEmpty, "late callbacks ignored")
        print("PASS EC-BTP: wire fixtures, all splits, checksums, bounds, state ordering, topology, subnet, retries, cancellation")
    }
}
