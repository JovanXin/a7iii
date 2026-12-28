// swift-tools-version: 5.8
// App project for Swift Playground on an iPad, or for Xcode.
import PackageDescription
import AppleProductTypes

let package = Package(
    name: "A7 Monitor",
    platforms: [.iOS("16.0")],
    products: [
        .iOSApplication(
            name: "A7 Monitor",
            targets: ["AppModule"],
            bundleIdentifier: "local.a7monitor.pad",
            displayVersion: "1.0",
            bundleVersion: "1",
            appIcon: .placeholder(icon: .camera),
            accentColor: .presetColor(.orange),
            supportedDeviceFamilies: [.pad, .phone],
            supportedInterfaceOrientations: [.landscapeRight, .landscapeLeft, .portrait, .portraitUpsideDown(.when(deviceFamilies: [.pad]))],
            capabilities: [
                .camera(purposeString: "A7 Monitor shows the live picture of the Sony camera on the USB cable."),
                .localNetwork(purposeString: "A7 Monitor talks to your camera over its Wi-Fi and can show the monitor on your other devices."),
                .appTransportSecurity(configuration: .init(allowsLocalNetworking: true)),
                .outgoingNetworkConnections()
            ],
            // the saved pictures show up in the Files app, under "On My iPhone"
            additionalInfoPlistContentFilePath: "Info.plist"
        )
    ],
    targets: [
        .executableTarget(name: "AppModule", path: ".", exclude: ["Info.plist"])
    ]
)
