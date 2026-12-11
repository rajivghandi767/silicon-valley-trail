import { useState, useEffect } from "react";
import { apiFetch } from "../utils/api";
import { MAX_REPORT_NOTE_LENGTH, REPORT_SUCCESS_CLOSE_MS } from "../constants";
import { DialogModal } from "./DialogModal";

export function ReportModal() {
  const [isOpen, setIsOpen] = useState(false);
  const [issueType, setIssueType] = useState("game_logic");
  const [userNote, setUserNote] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!success) {
      return;
    }
    const timeoutId = setTimeout(() => {
      setIsOpen(false);
      setSuccess(false);
      setUserNote("");
      setErrorMessage(null);
    }, REPORT_SUCCESS_CLOSE_MS);
    return () => clearTimeout(timeoutId);
  }, [success]);

  const handleClose = () => {
    setIsOpen(false);
    setErrorMessage(null);
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await apiFetch("/api/reports/", {
        method: "POST",
        body: { issue_type: issueType, user_note: userNote },
      });

      setSuccess(true);
    } catch (error) {
      if (import.meta.env.DEV) {
        console.error(error);
      }
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to send report. Network or server error.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setErrorMessage(null);
          setIsOpen(true);
        }}
        className="floating-report-btn"
        title="Report Issue"
        aria-label="Report Issue"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="24"
          height="24"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
        </svg>
      </button>

      <DialogModal
        isOpen={isOpen}
        onClose={handleClose}
        title="> Report an Issue_"
        closeLabel="Close report dialog"
      >
        {success ? (
          <div
            role="status"
            style={{
              color: "var(--accent-green)",
              padding: "2rem 0",
              textAlign: "center",
            }}
          >
            {"// Transmission successful. Thank you."}
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)}>
            {errorMessage && (
              <div role="alert" className="modal-error">
                {`// ERROR: ${errorMessage}`}
              </div>
            )}

            <div style={{ marginBottom: "1rem" }}>
              <label htmlFor="svt-issue-type" className="modal-label">
                Issue Category
              </label>
              <select
                id="svt-issue-type"
                name="issue_type"
                value={issueType}
                onChange={(e) => setIssueType(e.target.value)}
                className="modal-select"
                style={{ borderRadius: "4px" }}
              >
                <option value="game_logic">Game Logic / Math Error</option>
                <option value="ui_bug">UI / Display Glitch</option>
                <option value="typo">Typo / Spelling Error</option>
                <option value="other">Other Exception</option>
              </select>
            </div>

            <div style={{ marginBottom: "1.5rem" }}>
              <label htmlFor="svt-user-note" className="modal-label">
                Details
              </label>
              <textarea
                id="svt-user-note"
                name="user_note"
                required
                maxLength={MAX_REPORT_NOTE_LENGTH}
                rows={4}
                value={userNote}
                onChange={(e) => setUserNote(e.target.value)}
                className="modal-textarea"
                placeholder="Describe the exception..."
                style={{ borderRadius: "4px" }}
              />
            </div>

            <div className="modal-actions">
              <button
                type="button"
                onClick={handleClose}
                className="action-btn"
                style={{
                  borderColor: "var(--text-main)",
                  color: "var(--text-main)",
                  flexDirection: "row",
                }}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="action-btn"
                style={{ flexDirection: "row" }}
              >
                {isSubmitting ? "Sending..." : "Submit"}
              </button>
            </div>
          </form>
        )}
      </DialogModal>
    </>
  );
}
