import SwiftUI
#if os(macOS)
import AppKit
#endif

struct ContentView: View {
    @StateObject private var viewModel = ElvishPronouncerViewModel()
    @FocusState private var isInputFocused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    // Deterministic waveform bar heights to avoid non-deterministic layout churn
    private let waveformHeights: [CGFloat] = [8, 18, 12, 24, 15, 22, 10, 20, 14, 9]
    
    // Theme Colors aligning with the Mithlond presentation design
    let bgGradient = Gradient(colors: [Color(red: 8/255, green: 13/255, blue: 25/255), Color(red: 5/255, green: 8/255, blue: 16/255)])
    let accentCyan = Color(red: 0/255, green: 255/255, blue: 235/255)
    let accentGold = Color(red: 251/255, green: 191/255, blue: 36/255)
    let cardGlass = Color(red: 13/255, green: 22/255, blue: 38/255).opacity(0.55)
    
    var body: some View {
        ZStack {
            LinearGradient(gradient: bgGradient, startPoint: .topLeading, endPoint: .bottomTrailing)
                .ignoresSafeArea()
        }
            .overlay(
                // Cinematic ambient blur spots
                ZStack {
                    Circle()
                        .fill(Color.blue.opacity(0.12))
                        .frame(width: 400, height: 400)
                        .blur(radius: 80)
                        .offset(x: -150, y: -200)
                    
                    Circle()
                        .fill(accentCyan.opacity(0.08))
                        .frame(width: 300, height: 300)
                        .blur(radius: 60)
                        .offset(x: 150, y: 250)
                }
            )
            .overlay(
                ScrollView {
                    VStack(spacing: 24) {
                        
                        // Header Title
                        VStack(spacing: 6) {
                            Text("MITHLOND")
                                .font(.system(size: 13, weight: .bold, design: .monospaced))
                                .foregroundColor(accentCyan)
                                .tracking(4)
                            
                            Text("Pronouncing Elvish")
                                .font(.system(size: 32, weight: .black, design: .rounded))
                                .foregroundColor(.white)
                                .shadow(color: .blue.opacity(0.3), radius: 10, x: 0, y: 4)
                            
                            Text("A high-fidelity speech synthesizer for Quenya and Sindarin")
                                .font(.system(size: 14, weight: .regular))
                                .foregroundColor(.white.opacity(0.6))
                                .multilineTextAlignment(.center)
                                .padding(.horizontal)
                        }
                        .padding(.top, 40)
                        
                        // Main Control Panel (Glass Card)
                        VStack(spacing: 20) {
                            // Input Section
                            VStack(alignment: .leading, spacing: 8) {
                                HStack {
                                    Text("ELVISH PHRASE")
                                        .font(.system(size: 11, weight: .semibold))
                                        .foregroundColor(.white.opacity(0.4))
                                        .tracking(1)
                                    Spacer()
                                    Button(action: {
                                        viewModel.inputText = [
                                            "Elen síla lúmenn’ omentielvo",
                                            "Namárië! Nai hiruvalyë Valimar",
                                            "A Elbereth Gilthoniel",
                                            "Cuio mae, Mellón nin",
                                            "Pedo mellon a minno"
                                        ].randomElement() ?? "Namárië"
                                    }) {
                                        Label("Random", systemImage: "shuffle")
                                            .font(.system(size: 11, weight: .medium))
                                            .foregroundColor(accentCyan)
                                    }
                                    .buttonStyle(.plain)
                                }
                                
                                TextEditor(text: $viewModel.inputText)
                                    .font(.system(size: 18, weight: .medium, design: .serif))
                                    .foregroundColor(.white)
                                    .padding(12)
                                    .frame(height: 80)
                                    .background(Color.black.opacity(0.25))
                                    .cornerRadius(8)
                                    .overlay(
                                        RoundedRectangle(cornerRadius: 8)
                                            .stroke(Color.white.opacity(0.1), lineWidth: 1)
                                    )
                                    .focused($isInputFocused)
                            }
                            
                            // Configuration Controls
                            HStack(spacing: 16) {
                                // Voice Selector
                                VStack(alignment: .leading, spacing: 6) {
                                    Text("VOICE MODEL")
                                        .font(.system(size: 11, weight: .semibold))
                                        .foregroundColor(.white.opacity(0.4))
                                        .tracking(1)
                                    
                                    Picker("Voice", selection: $viewModel.selectedVoice) {
                                        ForEach(viewModel.voiceOptions, id: \.1) { option in
                                            Text(option.0).tag(option.1)
                                        }
                                    }
                                    .pickerStyle(.menu)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                                    .padding(.horizontal, 8)
                                    .frame(height: 38)
                                    .background(Color.white.opacity(0.05))
                                    .cornerRadius(6)
                                    .foregroundColor(.white)
                                }
                                .frame(maxWidth: .infinity)
                                
                                // Speed Slider
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack {
                                        Text("SPEED")
                                            .font(.system(size: 11, weight: .semibold))
                                            .foregroundColor(.white.opacity(0.4))
                                            .tracking(1)
                                        Spacer()
                                        Text(String(format: "%.1fx", viewModel.speed))
                                            .font(.system(size: 11, weight: .bold, design: .monospaced))
                                            .foregroundColor(accentCyan)
                                    }
                                    
                                    Slider(value: $viewModel.speed, in: 0.6...1.6, step: 0.1)
                                        .accentColor(accentCyan)
                                        .frame(height: 38)
                                }
                                .frame(maxWidth: .infinity)
                            }
                            
                            // Server Connection Settings (Collapsible)
                            DisclosureGroup {
                                TextField("Service Endpoint", text: $viewModel.backendHost)
                                    .font(.system(size: 13, design: .monospaced))
                                    .foregroundColor(.white)
                                    .padding(8)
                                    .background(Color.black.opacity(0.3))
                                    .cornerRadius(4)
                                    .padding(.top, 4)
                            } label: {
                                Text("Backend Server Settings")
                                    .font(.system(size: 11, weight: .medium))
                                    .foregroundColor(.white.opacity(0.3))
                            }
                            .accentColor(.white.opacity(0.3))
                            
                            // Generate & Play Button
                            Button(action: {
                                isInputFocused = false
                                viewModel.synthesizeAndPlay()
                            }) {
                                HStack {
                                    if viewModel.isSynthesizing {
                                        ProgressView()
                                            .progressViewStyle(CircularProgressViewStyle(tint: .black))
                                            .padding(.trailing, 8)
                                        Text("TRANSLATING & SYNTHESIZING...")
                                    } else {
                                        Image(systemName: "sparkles")
                                        Text("PRONOUNCE & SPEAK")
                                    }
                                }
                                .font(.system(size: 13, weight: .bold))
                                .foregroundColor(.black)
                                .frame(maxWidth: .infinity)
                                .frame(height: 48)
                                .background(accentCyan)
                                .cornerRadius(8)
                                .shadow(color: accentCyan.opacity(0.4), radius: 10, x: 0, y: 4)
                            }
                            .disabled(viewModel.isSynthesizing)
                            .buttonStyle(AnimatedButtonStyle())
                        }
                        .padding(24)
                        .background(cardGlass)
                        .cornerRadius(16)
                        .overlay(
                            RoundedRectangle(cornerRadius: 16)
                                .stroke(Color.white.opacity(0.06), lineWidth: 1)
                        )
                        .padding(.horizontal)
                        
                        // Error Panel if exists
                        if let error = viewModel.errorMessage {
                            HStack {
                                Image(systemName: "exclamationmark.triangle.fill")
                                    .foregroundColor(.red)
                                Text(error)
                                    .font(.system(size: 13, weight: .medium))
                                    .foregroundColor(.white.opacity(0.9))
                            }
                            .padding()
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(Color.red.opacity(0.15))
                            .cornerRadius(8)
                            .overlay(
                                RoundedRectangle(cornerRadius: 8)
                                    .stroke(Color.red.opacity(0.3), lineWidth: 1)
                            )
                            .padding(.horizontal)
                        }
                        
                        // Linguistic Display Panel (Syllables and IPA)
                        if !viewModel.syllablesRaw.isEmpty || !viewModel.phonemes.isEmpty {
                            VStack(spacing: 20) {
                                Text("LINGUISTIC METADATA")
                                    .font(.system(size: 11, weight: .bold))
                                    .foregroundColor(.white.opacity(0.3))
                                    .tracking(2)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                                
                                // Beautiful Syllabified Display with Stressed accents highlighted
                                VStack(alignment: .leading, spacing: 6) {
                                    Text("Syllable Breakdown:")
                                        .font(.system(size: 11, weight: .medium))
                                        .foregroundColor(.white.opacity(0.4))
                                    
                                    // Custom wrapped word layout
                                    FlowLayout(spacing: 12) {
                                        ForEach(0..<viewModel.syllablesStructured.count, id: \.self) { wordIndex in
                                            HStack(spacing: 2) {
                                                ForEach(0..<viewModel.syllablesStructured[wordIndex].count, id: \.self) { syllIndex in
                                                    let token = viewModel.syllablesStructured[wordIndex][syllIndex]
                                                    Text(token.text)
                                                        .font(.system(size: 22, weight: token.isStressed ? .bold : .light, design: .serif))
                                                        .foregroundColor(token.isStressed ? accentGold : .white)
                                                        .underline(token.isStressed, color: accentGold)
                                                    
                                                    // Dot separator between syllables, but not after the last syllable of the word
                                                    if syllIndex < viewModel.syllablesStructured[wordIndex].count - 1 {
                                                        Text("•")
                                                            .font(.system(size: 14, weight: .light))
                                                            .foregroundColor(.white.opacity(0.25))
                                                    }
                                                }
                                            }
                                            .padding(.horizontal, 10)
                                            .padding(.vertical, 6)
                                            .background(Color.white.opacity(0.04))
                                            .cornerRadius(6)
                                        }
                                    }
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                
                                Divider()
                                    .background(Color.white.opacity(0.06))
                                
                                // IPA Phonemes View
                                VStack(alignment: .leading, spacing: 6) {
                                    Text("Tolkien Phonemes (IPA):")
                                        .font(.system(size: 11, weight: .medium))
                                        .foregroundColor(.white.opacity(0.4))
                                    
                                    HStack(spacing: 12) {
                                        Text("/\(viewModel.phonemes)/")
                                            .font(.system(size: 18, weight: .medium, design: .monospaced))
                                            .foregroundColor(.green)
                                        
                                        Button(action: {
                                            #if os(macOS)
                                            NSPasteboard.general.clearContents()
                                            NSPasteboard.general.setString(viewModel.phonemes, forType: .string)
                                            #else
                                            UIPasteboard.general.string = viewModel.phonemes
                                            #endif
                                        }) {
                                            Image(systemName: "doc.on.doc")
                                                .font(.system(size: 13))
                                                .foregroundColor(.white.opacity(0.4))
                                        }
                                        .buttonStyle(.plain)
                                        .accessibilityLabel("Copy IPA phonemes")
                                        .help("Copy IPA phonemes to clipboard")
                                    }
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                
                                // Player Controls
                                if viewModel.hasAudio {
                                    Divider()
                                        .background(Color.white.opacity(0.06))
                                    
                                    HStack(spacing: 20) {
                                        // Play / Pause Toggle
                                        Button(action: {
                                            viewModel.togglePlayback()
                                        }) {
                                            Circle()
                                                .fill(Color.white.opacity(0.08))
                                                .frame(width: 44, height: 44)
                                                .overlay(
                                                    Image(systemName: viewModel.isPlaying ? "pause.fill" : "play.fill")
                                                        .font(.system(size: 16))
                                                        .foregroundColor(.white)
                                                )
                                        }
                                        .buttonStyle(.plain)
                                        .accessibilityLabel(viewModel.isPlaying ? "Pause audio" : "Play audio")
                                        .help(viewModel.isPlaying ? "Pause synthesized audio" : "Play synthesized audio")
                                        
                                        // Play again from beginning
                                        Button(action: {
                                            viewModel.playNativeAudio()
                                        }) {
                                            Label("Replay", systemImage: "arrow.clockwise")
                                                .font(.system(size: 13, weight: .medium))
                                                .foregroundColor(.white)
                                                .padding(.horizontal, 16)
                                                .padding(.vertical, 8)
                                                .background(Color.white.opacity(0.05))
                                                .cornerRadius(20)
                                        }
                                        .buttonStyle(.plain)
                                        
                                        // Simulated Active Waveform when audio is playing
                                        Spacer()
                                        HStack(spacing: 3) {
                                            ForEach(0..<waveformHeights.count, id: \.self) { i in
                                                RoundedRectangle(cornerRadius: 1)
                                                    .fill(viewModel.isPlaying ? accentCyan : Color.white.opacity(0.15))
                                                    .frame(width: 3, height: viewModel.isPlaying ? waveformHeights[i] : 4)
                                                    .animation(
                                                        (!reduceMotion && viewModel.isPlaying)
                                                            ? Animation.linear(duration: 0.25).repeatForever(autoreverses: true).delay(Double(i) * 0.04)
                                                            : nil,
                                                        value: viewModel.isPlaying
                                                    )
                                            }
                                        }
                                        .frame(height: 24)
                                        .accessibilityHidden(true)
                                    }
                                }
                            }
                            .padding(24)
                            .background(cardGlass)
                            .cornerRadius(16)
                            .overlay(
                                RoundedRectangle(cornerRadius: 16)
                                    .stroke(Color.white.opacity(0.06), lineWidth: 1)
                            )
                            .padding(.horizontal)
                        }
                    }
                    .padding(.bottom, 60)
                }
            )
            .onReceive(NotificationCenter.default.publisher(for: .triggerPronounce)) { _ in
                isInputFocused = false
                viewModel.synthesizeAndPlay()
            }
            .onReceive(NotificationCenter.default.publisher(for: .toggleAudioPlayback)) { _ in
                viewModel.togglePlayback()
            }
    }
}

// Custom simple FlowLayout helper for SwiftUI views (avoids clipping wrapped words)
struct FlowLayout: Layout {
    var spacing: CGFloat
    
    init(spacing: CGFloat = 8) {
        self.spacing = spacing
    }
    
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.replacingUnspecifiedDimensions().width
        var height: CGFloat = 0
        var currentX: CGFloat = 0
        var currentY: CGFloat = 0
        var maxHeightInLine: CGFloat = 0
        
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if currentX + size.width > width {
                currentX = 0
                currentY += maxHeightInLine + spacing
                maxHeightInLine = 0
            }
            maxHeightInLine = max(maxHeightInLine, size.height)
            currentX += size.width + spacing
        }
        
        height = currentY + maxHeightInLine
        return CGSize(width: width, height: height)
    }
    
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let width = bounds.width
        var currentX: CGFloat = bounds.minX
        var currentY: CGFloat = bounds.minY
        var maxHeightInLine: CGFloat = 0
        
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if currentX + size.width > width + bounds.minX {
                currentX = bounds.minX
                currentY += maxHeightInLine + spacing
                maxHeightInLine = 0
            }
            view.place(at: CGPoint(x: currentX, y: currentY), proposal: .unspecified)
            maxHeightInLine = max(maxHeightInLine, size.height)
            currentX += size.width + spacing
        }
    }
}

// Button click visual effect
struct AnimatedButtonStyle: ButtonStyle {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(reduceMotion ? 1.0 : (configuration.isPressed ? 0.97 : 1.0))
            .opacity(configuration.isPressed ? 0.9 : 1.0)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.1), value: configuration.isPressed)
    }
}
