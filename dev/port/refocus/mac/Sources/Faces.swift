// Finds faces and eyes in the live picture with Apple's own Vision framework, on this device. It says where a face is, never whose it is.
import Foundation
import Vision

final class FaceFinder {
    private let q = DispatchQueue(label: "a7.faces", qos: .userInitiated)
    private let hub: Hub
    private var busy = false, last = Date.distantPast          // on Hub.q
    init(_ hub: Hub) { self.hub = hub; hub.q.async { hub.onFrame = { [unowned self] in self.look($0) } } }

    private func look(_ jpeg: Data) {
        if busy || Date().timeIntervalSince(last) < 0.1 { return }
        busy = true; last = Date()
        q.async {
            let s = autoreleasepool { FaceFinder.find(jpeg) }
            self.hub.q.async { self.busy = false; self.hub.faces = s; self.hub.facesAt = Date() }
        }
    }
    /// "x,y,w,h,k;..." in thousandths from the upper left corner; k: 0 = face, 1 = eye
    static func find(_ jpeg: Data) -> String {
        let r = VNDetectFaceLandmarksRequest()
        do { try VNImageRequestHandler(data: jpeg, options: [:]).perform([r]) } catch { return "" }
        func part(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ k: Int) -> String {
            let v = [x, 1 - y - h, w, h].map { String(Int((max(0, min(1, $0)) * 1000).rounded())) }
            return v.joined(separator: ",") + ",\(k)"
        }
        var out: [String] = []
        for f in (r.results ?? []).sorted(by: { $0.boundingBox.width * $0.boundingBox.height > $1.boundingBox.width * $1.boundingBox.height }).prefix(8) {
            let b = f.boundingBox
            out.append(part(b.minX, b.minY, b.width, b.height, 0))
            for e in [f.landmarks?.leftEye, f.landmarks?.rightEye] {
                guard let p = e?.normalizedPoints, let x0 = p.map({ $0.x }).min(), let x1 = p.map({ $0.x }).max(), let y0 = p.map({ $0.y }).min(), let y1 = p.map({ $0.y }).max() else { continue }
                let w = Double(x1 - x0) * b.width * 1.3, cx = b.minX + Double(x0 + x1) / 2 * b.width, cy = b.minY + Double(y0 + y1) / 2 * b.height, h = max(w * 0.7, Double(y1 - y0) * b.height * 1.4)
                out.append(part(cx - w / 2, cy - h / 2, w, h, 1))
            }
        }
        return out.joined(separator: ";")
    }
}
