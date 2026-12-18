import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Explorer from "./pages/explorer/Explorer";
import About from "./pages/about/About";

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/" element={<Explorer />} />
        <Route path="/lake/:id/:slug?" element={<Explorer />} />
        <Route path="/about" element={<About />} />
        <Route path="*" element={<Explorer />} />
      </Routes>
    </BrowserRouter>
  );
}
