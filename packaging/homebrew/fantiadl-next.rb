class FantiadlNext < Formula
  desc "Resilient, modular Fantia downloader with parallel transfers and SQLite ledger"
  homepage "https://github.com/jiozhaoyue/fantiadl-next"
  version "2.2.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/jiozhaoyue/fantiadl-next/releases/download/v#{version}/fantiadl-next-macos-arm64"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/jiozhaoyue/fantiadl-next/releases/download/v#{version}/fantiadl-next-linux-x86_64"
    end
    on_arm do
      url "https://github.com/jiozhaoyue/fantiadl-next/releases/download/v#{version}/fantiadl-next-linux-arm64"
    end
  end

  def install
    bin_file = Dir["fantiadl-next-*"].first
    bin.install bin_file => "fantiadl-next"
    bin.install_symlink "fantiadl-next" => "fantiadl"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/fantiadl-next --version")
  end
end
