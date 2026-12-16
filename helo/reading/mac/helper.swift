// On-device text recognition and language model for macOS.
// Compiled on first use by helo/reading/mac/__init__.py. Makes no network calls.
import Foundation
import ImageIO
import Vision
#if canImport(FoundationModels)
import FoundationModels
#endif

struct Failure: Error { let message: String }

func emit(_ value: Any) {
    let data = try! JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
    FileHandle.standardOutput.write(data)
}

func ocr(_ path: String) throws {
    guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw Failure(message: "The image could not be opened.") }
    func recognise(_ languages: [String]) throws -> [VNRecognizedTextObservation] {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        request.recognitionLanguages = languages
        try VNImageRequestHandler(cgImage: image).perform([request])
        return request.results ?? []
    }
    func confidence(_ r: [VNRecognizedTextObservation]) -> Float {
        r.isEmpty ? 0 : r.map { $0.topCandidates(1).first?.confidence ?? 0 }.reduce(0, +) / Float(r.count)
    }
    // Arabic needs its own pass. Keep it when it finds a fair amount of Arabic script.
    let arabic = try recognise(["ar-SA", "en-US"])
    let text = arabic.compactMap { $0.topCandidates(1).first?.string }.joined()
    let letters = text.unicodeScalars.filter { CharacterSet.letters.contains($0) }
    let inArabic = letters.filter { (0x0600...0x06FF).contains($0.value) }.count
    let results = !letters.isEmpty && Double(inArabic) / Double(letters.count) > 0.3 ? arabic : try recognise(["de-DE", "en-US"])
    let lines: [[String: Any]] = results.compactMap { o in
        guard let c = o.topCandidates(1).first else { return nil }
        let b = o.boundingBox // origin is bottom left
        var words: [[String: Any]] = []
        for part in c.string.split(separator: " ") {
            guard let w = try? c.boundingBox(for: part.startIndex..<part.endIndex)?.boundingBox else { continue }
            words.append(["text": String(part), "box": [Double(w.minX), Double(1 - w.maxY), Double(w.width), Double(w.height)]])
        }
        let run = Double(o.topRight.x - o.topLeft.x)
        // How far the line falls per page width, so that a tilted photo can be straightened.
        return ["text": c.string, "confidence": Double(c.confidence), "slope": run > 0.05 ? Double(o.topLeft.y - o.topRight.y) / run : 0,
                "box": [Double(b.minX), Double(1 - b.maxY), Double(b.width), Double(b.height)], "words": words]
    }
    emit(["lines": lines, "confidence": Double(confidence(results))])
}

#if canImport(FoundationModels)
@available(macOS 26.0, *)
func convert(_ s: [String: Any], _ name: String) throws -> DynamicGenerationSchema {
    let description = s["description"] as? String
    if let options = s["enum"] as? [String] {
        return DynamicGenerationSchema(name: name, description: description, anyOf: options)
    }
    switch s["type"] as? String {
    case "string": return DynamicGenerationSchema(type: String.self)
    case "integer": return DynamicGenerationSchema(type: Int.self)
    case "boolean": return DynamicGenerationSchema(type: Bool.self)
    case "array":
        return DynamicGenerationSchema(arrayOf: try convert(s["items"] as! [String: Any], name + "Item"),
                                       maximumElements: s["maxItems"] as? Int)
    case "object":
        let all = s["properties"] as! [String: [String: Any]]
        let order = s["required"] as? [String] ?? all.keys.sorted()
        return DynamicGenerationSchema(name: name, description: description, properties: try order.map { key in
            .init(name: key, description: all[key]!["description"] as? String,
                  schema: try convert(all[key]!, name + key.prefix(1).uppercased() + key.dropFirst()))
        })
    default: throw Failure(message: "Unsupported schema.")
    }
}

@available(macOS 26.0, *)
func generate() async throws {
    let input = try JSONSerialization.jsonObject(with: FileHandle.standardInput.readDataToEndOfFile()) as! [String: Any]
    let schema = try GenerationSchema(root: convert(input["schema"] as! [String: Any], "Answer"), dependencies: [])
    let session = LanguageModelSession(model: .default, instructions: input["instructions"] as! String)
    let answer = try await session.respond(to: input["prompt"] as! String, schema: schema,
                                           options: GenerationOptions(sampling: .greedy, maximumResponseTokens: input["max_tokens"] as? Int))
    FileHandle.standardOutput.write(answer.content.jsonString.data(using: .utf8)!)
}

@available(macOS 26.0, *)
func status() {
    let model = SystemLanguageModel.default
    var reason = ""
    if case .unavailable(let r) = model.availability { reason = "\(r)" }
    emit(["available": model.isAvailable, "reason": reason, "context": model.contextSize,
          "languages": model.supportedLanguages.map { $0.languageCode?.identifier ?? "" }])
}
#endif

@main
struct Helper {
    static func main() async {
        let args = CommandLine.arguments
        do {
            switch args.count > 1 ? args[1] : "" {
            case "ocr" where args.count > 2: try ocr(args[2])
            #if canImport(FoundationModels)
            case "generate": if #available(macOS 26.0, *) { try await generate() } else { throw Failure(message: "Needs macOS 26.") }
            case "status": if #available(macOS 26.0, *) { status() } else { emit(["available": false, "reason": "Needs macOS 26."]) }
            #else
            case "status": emit(["available": false, "reason": "Needs the macOS 26 SDK."])
            #endif
            default: throw Failure(message: "Unknown command.")
            }
        } catch let e as Failure {
            FileHandle.standardError.write(e.message.data(using: .utf8)!); exit(1)
        } catch {
            // The error type only: descriptions can quote the document.
            var kind = "Something failed inside macOS (\(String(describing: type(of: error)))). Try again."
            #if canImport(FoundationModels)
            if #available(macOS 26.0, *), let g = error as? LanguageModelSession.GenerationError {
                switch g {
                case .exceededContextWindowSize: kind = "The page is too long for this model."
                case .guardrailViolation: kind = "The model declined this text (safety filter)."
                case .unsupportedLanguageOrLocale: kind = "This model does not support the language of the document."
                case .refusal: kind = "The model refused to answer."
                default: kind = "The model failed to answer."
                }
            }
            #endif
            FileHandle.standardError.write(kind.data(using: .utf8)!); exit(1)
        }
    }
}
