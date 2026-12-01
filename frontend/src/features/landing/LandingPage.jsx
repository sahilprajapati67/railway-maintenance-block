import { useState } from 'react'
import { Link } from 'react-router-dom'

export default function LandingPage() {
  const [imageError, setImageError] = useState(false)

  return (
    <div className="min-h-screen flex flex-col bg-rs-bg text-rs-text font-sans">
      {/* Header per §6 */}
      <header className="h-16 bg-rs-surface border-b border-rs-border px-6 flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-3">
          <img
            src="/images/logo.jpg"
            alt="RailSync"
            className="h-9 w-auto rounded-lg object-contain shadow-sm"
          />
          <span className="text-xl font-bold tracking-tight text-rs-text">RailSync</span>
        </div>
        <nav className="hidden md:flex items-center gap-8 text-sm font-medium text-rs-muted" aria-label="Main navigation">
          <a href="#home" className="text-rs-primary hover:text-rs-primary-hover">Home</a>
          <a href="#features" className="hover:text-rs-text">Features</a>
          <a href="#about" className="hover:text-rs-text">About</a>
          <a href="#contact" className="hover:text-rs-text">Contact</a>
        </nav>
        <div className="flex items-center gap-3">
          <Link
            to="/demo"
            className="text-sm font-medium text-rs-text hover:text-rs-primary px-3 py-1.5"
          >
            Demo Guide
          </Link>
          <Link
            to="/login"
            className="rounded-lg bg-rs-primary hover:bg-rs-primary-hover text-white text-sm font-medium px-4 py-2 transition-colors focus:outline-none focus:ring-2 focus:ring-rs-focus focus:ring-offset-2"
          >
            Sign In
          </Link>
        </div>
      </header>

      {/* Hero Section per §6 */}
      <section
        id="home"
        className="relative overflow-hidden bg-[#191E24] text-white py-20 px-6 lg:px-12 flex flex-col lg:flex-row items-center justify-between gap-12"
      >
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-cover bg-center rotate-180 pointer-events-none"
          style={{ backgroundImage: "url('/images/network-bg.jpg')" }}
        />
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 border border-white/20 text-xs font-semibold text-rs-hero-accent mb-6">
            <span>PROTOTYPE DECISION SUPPORT</span>
          </div>
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-tight">
            Smarter Railways. On Time Always.
          </h1>
          <p className="mt-5 text-lg text-white leading-relaxed">
            AI-assisted railway maintenance planning and block scheduling (decision support)
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              to="/login"
              className="rounded-lg bg-black text-rs-primary hover:bg-slate-100 font-semibold px-6 py-3 text-base shadow-sm transition-all focus:outline-none focus:ring-2 focus:ring-white focus:ring-offset-2 focus:ring-offset-rs-hero-to"
            >
              Get Started
            </Link>
            <Link
              to="/demo"
              className="rounded-lg bg-white/15 hover:bg-white/20 text-white border border-white/25 font-semibold px-6 py-3 text-base backdrop-blur-sm transition-all focus:outline-none focus:ring-2 focus:ring-rs-hero-accent"
            >
              Watch Demo
            </Link>
          </div>
          <div className="mt-8 pt-4 border-t border-white/15 text-xs text-slate-300">
            Academic prototype — simulated data — not connected to railway systems
          </div>
        </div>

        {/* Hero image with inline SVG fallback */}
        <div className="relative z-10 w-full max-w-lg rounded-2xl overflow-hidden border border-white/20 shadow-2xl bg-slate-900/40 p-2 flex items-center justify-center">
          {!imageError ? (
            <img
              src="/images/hero-train.jpg"
              alt="RailSync simulated railway network visualization"
              className="w-full h-auto rounded-xl object-cover max-h-80"
              onError={() => setImageError(true)}
            />
          ) : (
            <svg
              className="w-full h-64 text-rs-hero-accent p-6"
              viewBox="0 0 400 240"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-label="Simulated train illustration"
            >
              <rect width="400" height="240" rx="12" fill="#0B1F66" />
              <path d="M40 180H360" stroke="#67E8F9" strokeWidth="4" strokeDasharray="12 8" />
              <rect x="100" y="70" width="200" height="90" rx="16" fill="#1E4FD8" stroke="#67E8F9" strokeWidth="2" />
              <circle cx="140" cy="115" r="14" fill="#FFFFFF" />
              <circle cx="260" cy="115" r="14" fill="#FFFFFF" />
              <rect x="175" y="105" width="50" height="20" rx="4" fill="#67E8F9" />
              <text x="200" y="215" textAnchor="middle" fill="#CBD5E1" fontSize="12" fontFamily="sans-serif">
                RailSync Simulated Corridor (Visual Model)
              </text>
            </svg>
          )}
        </div>
      </section>

      {/* 4 Feature Tiles per §6 */}
      <section id="features" className="py-20 px-6 max-w-7xl mx-auto w-full">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl font-bold tracking-tight text-rs-text">
            Four Pillars of Corridor Planning
          </h2>
          <p className="mt-3 text-base text-rs-muted">
            End-to-end simulated workflow from telemetry to authorized scheduling proposals.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8">
          {/* Tile 1 */}
          <div className="bg-rs-surface border border-rs-border rounded-xl p-6 shadow-card hover:shadow-pop transition-shadow">
            <div className="w-10 h-10 rounded-lg bg-rs-info-soft text-rs-info flex items-center justify-center font-bold mb-4">
              1
            </div>
            <h3 className="text-lg font-semibold text-rs-text mb-2">Simulated Train Tracking</h3>
            <p className="text-sm text-rs-muted leading-relaxed">
              Track section occupancy and corridor movement driven by a high-fidelity synthetic timetable and simulator.
            </p>
          </div>

          {/* Tile 2 */}
          <div className="bg-rs-surface border border-rs-border rounded-xl p-6 shadow-card hover:shadow-pop transition-shadow">
            <div className="w-10 h-10 rounded-lg bg-rs-ai-soft text-rs-ai flex items-center justify-center font-bold mb-4">
              2
            </div>
            <h3 className="text-lg font-semibold text-rs-text mb-2">AI-assisted Prioritisation</h3>
            <p className="text-sm text-rs-muted leading-relaxed">
              Multi-criteria urgency and severity scoring providing transparent points breakdown for maintenance tasks.
            </p>
          </div>

          {/* Tile 3 */}
          <div className="bg-rs-surface border border-rs-border rounded-xl p-6 shadow-card hover:shadow-pop transition-shadow">
            <div className="w-10 h-10 rounded-lg bg-rs-primary-soft text-rs-primary flex items-center justify-center font-bold mb-4">
              3
            </div>
            <h3 className="text-lg font-semibold text-rs-text mb-2">Optimised Block Scheduling</h3>
            <p className="text-sm text-rs-muted leading-relaxed">
              Constraint-based mathematical solver maximizing maintenance throughput while honoring corridor train paths.
            </p>
          </div>

          {/* Tile 4 */}
          <div className="bg-rs-surface border border-rs-border rounded-xl p-6 shadow-card hover:shadow-pop transition-shadow">
            <div className="w-10 h-10 rounded-lg bg-rs-success-soft text-rs-success flex items-center justify-center font-bold mb-4">
              4
            </div>
            <h3 className="text-lg font-semibold text-rs-text mb-2">Human Review & Approval</h3>
            <p className="text-sm text-rs-muted leading-relaxed">
              Mandatory human-in-the-loop review workflow for schedule runs with strict role-based separation of duties.
            </p>
          </div>
        </div>
      </section>

      {/* Key Features Section */}
      <section id="about" className="py-16 bg-rs-surface-alt border-y border-rs-border px-6">
        <div className="max-w-5xl mx-auto">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-rs-text">Key Platform Capabilities</h2>
            <p className="text-sm text-rs-muted mt-2">Built with modern constraint optimization and strict provenance transparency</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="bg-rs-surface p-6 rounded-xl border border-rs-border">
              <h4 className="font-semibold text-rs-text mb-1">Spatial-Temporal Conflict Triage</h4>
              <p className="text-xs text-rs-muted">Heuristic conflict detection identifying spatial overlaps and unassigned window bottlenecks.</p>
            </div>
            <div className="bg-rs-surface p-6 rounded-xl border border-rs-border">
              <h4 className="font-semibold text-rs-text mb-1">Data Provenance Badges</h4>
              <p className="text-xs text-rs-muted">Every data point explicitly displays its source: SIMULATED, PUBLIC_REFERENCE, or DERIVED.</p>
            </div>
            <div className="bg-rs-surface p-6 rounded-xl border border-rs-border">
              <h4 className="font-semibold text-rs-text mb-1">Audit Trail & Compliance</h4>
              <p className="text-xs text-rs-muted">Complete immutability of approval logs, solver run parameters, and reviewer feedback.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Contact Section */}
      <section id="contact" className="py-16 px-6 max-w-4xl mx-auto text-center">
        <h2 className="text-2xl font-bold text-rs-text mb-3">Academic Research Prototype</h2>
        <p className="text-sm text-rs-muted max-w-xl mx-auto mb-6">
          RailSync is an engineering project demonstrating modern mathematical optimization and AI decision support for railway logistics.
        </p>
        <div className="inline-flex items-center gap-4">
          <Link
            to="/demo"
            className="text-sm font-semibold text-rs-primary hover:underline"
          >
            Explore the Demo Guide →
          </Link>
        </div>
      </section>

      {/* Footer per §6 & §1 */}
      <footer className="mt-auto py-8 bg-rs-surface border-t border-rs-border px-6 text-center text-xs text-rs-muted">
        <p className="font-medium text-rs-text mb-2">
          Academic prototype — simulated data — not connected to railway systems
        </p>
        <p>
          RailSync Project · MIT License · Open Source Simulation Environment
        </p>
      </footer>
    </div>
  )
}
