"use client";

import { useEffect } from "react";

export default function Home() {
  useEffect(() => {
    // Redirect to dashboard with HTML UI + backend integration
    window.location.href = "/dashboard";
  }, []);

  return (
    <div style={{
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      height: "100vh",
      background: "#f5f7f7",
    }}>
      <div style={{ textAlign: "center" }}>
        <div style={{
          width: "48px",
          height: "48px",
          borderRadius: "50%",
          border: "4px solid #12A3A0",
          borderTopColor: "transparent",
          animation: "spin 1s linear infinite",
          margin: "0 auto 16px",
        }} />
        <p style={{ color: "#6C7778", fontSize: "14px" }}>Loading Enterprise Brain...</p>
        <style>{`
          @keyframes spin {
            to { transform: rotate(360deg); }
          }
        `}</style>
      </div>
    </div>
  );
}
