"use client";

export default function Home() {
  return (
    <div style={{ position: "relative", width: "100%", height: "100vh" }}>
      <iframe
        src="/enterprise-brochure.html"
        style={{
          width: "100%",
          height: "100%",
          border: "none",
          display: "block",
        }}
        title="Enterprise Brain Brochure"
      />
      <button
        onClick={() => window.location.href = "/login"}
        style={{
          position: "fixed",
          top: "13px",
          right: "200px",
          background: "#E74C3C",
          color: "#fff",
          padding: "10px 24px",
          borderRadius: "8px",
          border: "none",
          fontWeight: "700",
          fontSize: "13px",
          cursor: "pointer",
          zIndex: 100,
          boxShadow: "0 4px 12px rgba(231, 76, 60, 0.3)",
          transition: "all 0.3s ease",
          fontFamily: "inherit",
        }}
        onMouseEnter={(e) => {
          e.currentTarget.style.transform = "translateY(-2px)";
          e.currentTarget.style.boxShadow = "0 8px 20px rgba(231, 76, 60, 0.4)";
        }}
        onMouseLeave={(e) => {
          e.currentTarget.style.transform = "translateY(0)";
          e.currentTarget.style.boxShadow = "0 4px 12px rgba(231, 76, 60, 0.3)";
        }}
      >
        Login
      </button>
    </div>
  );
}
