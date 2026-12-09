// Optional macOS 14+ foreground proposals. Pass an orientation-baked photo.
import Foundation
import Vision
import CoreVideo

struct ProposalError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

@available(macOS 14.0, *)
func maskData(_ buffer: CVPixelBuffer) throws -> Data {
    guard CVPixelBufferLockBaseAddress(buffer, .readOnly) == kCVReturnSuccess else {
        throw ProposalError("Cannot lock the mask buffer")
    }
    defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
    guard let start = CVPixelBufferGetBaseAddress(buffer) else {
        throw ProposalError("Mask has no readable pixels")
    }
    let format = CVPixelBufferGetPixelFormatType(buffer)
    guard format == kCVPixelFormatType_OneComponent32Float || format == kCVPixelFormatType_OneComponent8 else {
        throw ProposalError("Unsupported mask pixel format: \(format)")
    }
    let width = CVPixelBufferGetWidth(buffer), height = CVPixelBufferGetHeight(buffer)
    let stride = CVPixelBufferGetBytesPerRow(buffer)
    var pixels = [UInt8](repeating: 0, count: width * height)
    for y in 0..<height {
        let row = start.advanced(by: stride * y)
        for x in 0..<width {
            let selected: Bool
            if format == kCVPixelFormatType_OneComponent32Float {
                selected = row.assumingMemoryBound(to: Float.self)[x] >= 0.5
            } else {
                selected = row.assumingMemoryBound(to: UInt8.self)[x] >= 128
            }
            pixels[y * width + x] = selected ? 255 : 0
        }
    }
    var pgm = Data("P5\n\(width) \(height)\n255\n".utf8)
    pgm.append(contentsOf: pixels)
    return pgm
}

@available(macOS 14.0, *)
func propose(photo: URL, destination: URL) throws {
    let fm = FileManager.default
    guard !fm.fileExists(atPath: destination.path) else {
        throw ProposalError("Choose a new output directory")
    }
    let request = VNGenerateForegroundInstanceMaskRequest()
    let handler = VNImageRequestHandler(url: photo, options: [:])
    try handler.perform([request])
    let parent = destination.deletingLastPathComponent()
    try fm.createDirectory(at: parent, withIntermediateDirectories: true)
    let stage = parent.appendingPathComponent(".proposals-" + UUID().uuidString)
    try fm.createDirectory(at: stage, withIntermediateDirectories: false)
    defer { if fm.fileExists(atPath: stage.path) { try? fm.removeItem(at: stage) } }
    var count = 0
    if let result = request.results?.first {
        for index in result.allInstances {
            let buffer = try result.generateScaledMaskForImage(forInstances: IndexSet(integer: index),
                                                               from: handler)
            let file = stage.appendingPathComponent(String(format: "instance-%03d.pgm", index))
            try maskData(buffer).write(to: file)
            count += 1
        }
    }
    try fm.moveItem(at: stage, to: destination)
    print("\(count) foreground proposal(s)")
}

do {
    guard CommandLine.arguments.count == 3 else {
        throw ProposalError("Usage: photo_instances PHOTO NEW_OUTPUT_DIR")
    }
    if #available(macOS 14.0, *) {
        try propose(photo: URL(fileURLWithPath: CommandLine.arguments[1]),
                    destination: URL(fileURLWithPath: CommandLine.arguments[2]))
    } else {
        throw ProposalError("Foreground instance masks require macOS 14 or later")
    }
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
    exit(1)
}
