import { useEffect } from "react";
import { SearchBar } from "../components/SearchBar.tsx";
import { EmptyState } from "../components/States.tsx";

export function NotFoundPage() {
  useEffect(() => {
    document.title = "Page not found · AnimeVerse";
  }, []);
  return (
    <div className="page">
      <h1>Page not found</h1>
      <EmptyState title="This address does not exist in AnimeVerse">
        <p>Search for what you were looking for instead.</p>
      </EmptyState>
      <SearchBar size="md" showFilters={false} />
    </div>
  );
}
