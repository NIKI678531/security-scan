import { Link } from "react-router-dom";

import { EmptyState } from "../components/States";

export default function NotFoundPage() {
  return (
    <div className="page">
      <div className="card">
        <EmptyState title="Page not found">
          <Link to="/">Back to Overview</Link>
        </EmptyState>
      </div>
    </div>
  );
}
