/**
 * PartLens Ingestion & Real-Time Event Management Module
 * Connects to Server-Sent Events (SSE) for live batch notifications,
 * manages the Watch-Folder settings UI, and updates the Ingestion status chips.
 */

(function() {
    let sseSource = null;
    let sseReconnectTimer = null;
    let isIngestionOnline = false;

    // Toast Notification System
    function showToast(title, message, options = {}) {
        const container = document.getElementById('toast-container');
        if (!container) return;

        const toast = document.createElement('div');
        toast.style.cssText = `
            pointer-events: auto;
            background: var(--surface-elevated, #27272a);
            border: 1px solid var(--accent, #3b82f6);
            border-left: 4px solid var(--accent, #3b82f6);
            border-radius: 8px;
            padding: 12px 16px;
            color: var(--text, #f4f4f5);
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.4);
            min-width: 280px;
            max-width: 380px;
            font-size: 0.82rem;
            display: flex;
            flex-direction: column;
            gap: 6px;
            animation: toast-slide-in 0.3s ease-out forwards;
            transition: opacity 0.3s ease, transform 0.3s ease;
        `;

        let actionBtnHtml = '';
        if (options.actionLabel && typeof options.onAction === 'function') {
            actionBtnHtml = `
                <button type="button" class="btn btn-primary btn-toast-action" style="padding: 4px 10px; font-size: 0.75rem; font-weight: 700; align-self: flex-start; margin-top: 4px;">
                    ${options.actionLabel}
                </button>
            `;
        }

        toast.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                <strong style="color: var(--text); font-size: 0.85rem; display: flex; align-items: center; gap: 6px;">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 14 14"/></svg>
                    ${title}
                </strong>
                <button type="button" class="btn-toast-close" style="background: none; border: none; color: var(--muted); cursor: pointer; padding: 2px; line-height: 1;" title="Schließen">
                    &times;
                </button>
            </div>
            <div style="color: var(--text-secondary); line-height: 1.35; font-size: 0.78rem;">${message}</div>
            ${actionBtnHtml}
        `;

        const closeBtn = toast.querySelector('.btn-toast-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => removeToast(toast));
        }

        const actionBtn = toast.querySelector('.btn-toast-action');
        if (actionBtn && options.onAction) {
            actionBtn.addEventListener('click', () => {
                try { options.onAction(); } catch (e) { console.error(e); }
                removeToast(toast);
            });
        }

        container.appendChild(toast);

        const duration = options.duration || 8000;
        const autoTimer = setTimeout(() => removeToast(toast), duration);

        function removeToast(el) {
            clearTimeout(autoTimer);
            el.style.opacity = '0';
            el.style.transform = 'translateY(10px)';
            setTimeout(() => {
                if (el.parentNode) el.parentNode.removeChild(el);
            }, 300);
        }
    }
    window.showToast = showToast;

    // Update Status Indicators across UI
    function updateIngestionStatusUI(state) {
        isIngestionOnline = Boolean(state && state.online);
        const statusBadge = document.getElementById('ingestion-status-badge');
        const statusDot = document.getElementById('ingestion-status-dot');
        const statusText = document.getElementById('ingestion-status-text');
        const offlineBanner = document.getElementById('ingestion-offline-banner');
        const chipIngestion = document.getElementById('chip-ingestion');
        const chipIngestVal = document.getElementById('chip-ingest-val');

        const pendingEl = document.getElementById('ingest-stat-pending');
        const processedEl = document.getElementById('ingest-stat-processed');
        const lastBatchEl = document.getElementById('ingest-stat-last-batch');

        const hb = (state && state.last_heartbeat) || {};

        if (isIngestionOnline) {
            if (statusDot) {
                statusDot.style.background = '#10b981';
                statusDot.style.boxShadow = '0 0 6px #10b981';
            }
            if (statusText) {
                const pendingTxt = hb.pending_files ? ` (${hb.pending_files} wartend)` : '';
                statusText.innerText = `Online: ${hb.status || 'idle'}${pendingTxt}`;
                statusText.style.color = '#10b981';
            }
            if (offlineBanner) offlineBanner.style.display = 'none';

            if (chipIngestion) {
                chipIngestion.style.display = 'inline-flex';
                chipIngestion.className = 'status-chip ready';
            }
            if (chipIngestVal) {
                chipIngestVal.innerText = hb.status === 'processing' ? 'Aktiv...' : 'Online';
            }

            if (pendingEl) pendingEl.innerText = hb.pending_files ?? 0;
            if (processedEl) processedEl.innerText = hb.processed_count_session ?? 0;
            if (lastBatchEl) {
                if (hb.last_batch_time) {
                    const d = new Date(hb.last_batch_time * 1000);
                    lastBatchEl.innerText = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
                } else {
                    lastBatchEl.innerText = 'Noch keiner';
                }
            }
        } else {
            if (statusDot) {
                statusDot.style.background = 'var(--muted)';
                statusDot.style.boxShadow = 'none';
            }
            if (statusText) {
                statusText.innerText = 'Offline (Nicht verbunden)';
                statusText.style.color = 'var(--muted)';
            }
            if (offlineBanner) offlineBanner.style.display = 'block';

            if (chipIngestion) {
                chipIngestion.style.display = 'inline-flex';
                chipIngestion.className = 'status-chip standby';
            }
            if (chipIngestVal) chipIngestVal.innerText = 'Offline';

            if (pendingEl) pendingEl.innerText = '–';
            if (processedEl) processedEl.innerText = '–';
            if (lastBatchEl) lastBatchEl.innerText = '–';
        }
    }

    // Populate Settings Form Inputs
    function populateIngestionSettingsForm(cfg) {
        if (!cfg) return;
        const autoLabelInput = document.getElementById('ingest-auto-label');
        const quietPeriodInput = document.getElementById('ingest-quiet-period');
        const maxWaitInput = document.getElementById('ingest-max-wait');
        const stabilityInput = document.getElementById('ingest-stability');
        const splitSelect = document.getElementById('ingest-default-split');
        const tagsInput = document.getElementById('ingest-default-tags');

        const optFootprint = document.getElementById('ingest-opt-footprint');
        const optMarking = document.getElementById('ingest-opt-marking');
        const optSubgroup = document.getElementById('ingest-opt-subgroup');

        if (autoLabelInput && cfg.auto_label_enabled !== undefined) autoLabelInput.checked = Boolean(cfg.auto_label_enabled);
        if (quietPeriodInput && cfg.quiet_period_sec !== undefined) quietPeriodInput.value = cfg.quiet_period_sec;
        if (maxWaitInput && cfg.max_wait_sec !== undefined) maxWaitInput.value = cfg.max_wait_sec;
        if (stabilityInput && cfg.stability_delay_sec !== undefined) stabilityInput.value = cfg.stability_delay_sec;
        if (splitSelect && cfg.default_split) splitSelect.value = cfg.default_split;
        if (tagsInput && cfg.default_tags) {
            tagsInput.value = Array.isArray(cfg.default_tags) ? cfg.default_tags.join(', ') : cfg.default_tags;
        }

        if (optFootprint && cfg.detect_footprint !== undefined) optFootprint.checked = Boolean(cfg.detect_footprint);
        if (optMarking && cfg.detect_part_marking !== undefined) optMarking.checked = Boolean(cfg.detect_part_marking);
        if (optSubgroup && cfg.detect_ic_subgroup !== undefined) optSubgroup.checked = Boolean(cfg.detect_ic_subgroup);
    }

    // Save Ingestion Settings
    async function saveIngestionSettings() {
        const feedback = document.getElementById('ingest-save-feedback');
        const btn = document.getElementById('btn-save-ingest-settings');

        const autoLabelInput = document.getElementById('ingest-auto-label');
        const quietPeriodInput = document.getElementById('ingest-quiet-period');
        const maxWaitInput = document.getElementById('ingest-max-wait');
        const stabilityInput = document.getElementById('ingest-stability');
        const splitSelect = document.getElementById('ingest-default-split');
        const tagsInput = document.getElementById('ingest-default-tags');

        const optFootprint = document.getElementById('ingest-opt-footprint');
        const optMarking = document.getElementById('ingest-opt-marking');
        const optSubgroup = document.getElementById('ingest-opt-subgroup');

        const rawTags = (tagsInput ? tagsInput.value : '').split(',').map(t => t.trim()).filter(Boolean);

        const payload = {
            auto_label_enabled: autoLabelInput ? autoLabelInput.checked : true,
            quiet_period_sec: quietPeriodInput ? parseFloat(quietPeriodInput.value) || 300.0 : 300.0,
            max_wait_sec: maxWaitInput ? parseFloat(maxWaitInput.value) || 900.0 : 900.0,
            stability_delay_sec: stabilityInput ? parseFloat(stabilityInput.value) || 10.0 : 10.0,
            default_split: splitSelect ? splitSelect.value : 'train',
            default_tags: rawTags.length > 0 ? rawTags : ['needs-review', 'watch-import'],
            detect_footprint: optFootprint ? optFootprint.checked : true,
            detect_part_marking: optMarking ? optMarking.checked : true,
            detect_ic_subgroup: optSubgroup ? optSubgroup.checked : true
        };

        try {
            if (btn) btn.disabled = true;
            if (feedback) {
                feedback.innerText = 'Speichere Ingestion-Konfiguration...';
                feedback.style.color = 'var(--text-secondary)';
            }

            const res = await CTApi.saveIngestionSettings(payload);
            if (feedback) {
                feedback.innerText = '✓ Gespeichert & an Watcher übermittelt!';
                feedback.style.color = '#10b981';
                setTimeout(() => { feedback.innerText = ''; }, 4000);
            }
        } catch (err) {
            console.error('Failed to save ingestion settings:', err);
            if (feedback) {
                feedback.innerText = `Fehler: ${err.message}`;
                feedback.style.color = '#ef4444';
            }
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    // Connect to Server-Sent Events (SSE) stream
    function initIngestionSSE() {
        if (sseSource) {
            sseSource.close();
            sseSource = null;
        }

        try {
            sseSource = new EventSource('/api/ingestion/events/stream');

            sseSource.addEventListener('ingestion_status', (evt) => {
                try {
                    const data = JSON.parse(evt.data);
                    updateIngestionStatusUI(data);
                    if (data && data.config) {
                        populateIngestionSettingsForm(data.config);
                    }
                } catch (e) {
                    console.error('Error parsing ingestion_status event:', e);
                }
            });

            sseSource.addEventListener('batch_completed', (evt) => {
                try {
                    const data = JSON.parse(evt.data);
                    const count = data.batch_size || 0;
                    const sampleIds = data.sample_ids || [];

                    // Show Toast Notification
                    showToast(
                        'Watch-Folder Batch importiert',
                        `${count} neue(s) Bild(er) wurden im Hintergrund automatisch verarbeitet und warten auf Überprüfung.`,
                        {
                            actionLabel: 'Jetzt sichten (Review-Queue)',
                            onAction: () => {
                                const navDatasetBtn = document.getElementById('nav-dataset-btn');
                                if (typeof switchAppView === 'function' && navDatasetBtn) {
                                    switchAppView(navDatasetBtn);
                                }
                                if (typeof filterGalleryByUnreviewed === 'function') {
                                    filterGalleryByUnreviewed();
                                }
                            }
                        }
                    );

                    // Refresh dataset statistics & badges
                    if (typeof fetchDatasetStats === 'function') {
                        fetchDatasetStats();
                    }

                    // If gallery is currently open with unreviewed filter, reload samples live
                    if (typeof currentGalleryFilterTag !== 'undefined' && currentGalleryFilterTag === 'needs-review') {
                        if (typeof loadGallerySamples === 'function') {
                            loadGallerySamples();
                        }
                    }
                } catch (e) {
                    console.error('Error handling batch_completed event:', e);
                }
            });

            sseSource.addEventListener('config_updated', (evt) => {
                try {
                    const newCfg = JSON.parse(evt.data);
                    populateIngestionSettingsForm(newCfg);
                } catch (e) {
                    console.error('Error handling config_updated event:', e);
                }
            });

            sseSource.onerror = () => {
                // Connection lost or server restarting, retry with exponential backoff
                if (sseSource) {
                    sseSource.close();
                    sseSource = null;
                }
                clearTimeout(sseReconnectTimer);
                sseReconnectTimer = setTimeout(initIngestionSSE, 10000);
            };

        } catch (err) {
            console.warn('SSE not supported or connection error:', err);
        }
    }

    // Initialize listeners on DOM ready
    document.addEventListener('DOMContentLoaded', () => {
        const saveBtn = document.getElementById('btn-save-ingest-settings');
        if (saveBtn) {
            saveBtn.addEventListener('click', saveIngestionSettings);
        }

        const chipIngestion = document.getElementById('chip-ingestion');
        const navSettingsBtn = document.getElementById('nav-settings-btn');
        if (chipIngestion && navSettingsBtn) {
            chipIngestion.addEventListener('click', () => {
                if (typeof switchAppView === 'function') {
                    switchAppView(navSettingsBtn);
                    const card = document.getElementById('ingestion-settings-card');
                    if (card) {
                        card.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    }
                }
            });
        }

        // Start SSE stream
        initIngestionSSE();
    });

    window.initIngestionSSE = initIngestionSSE;
    window.updateIngestionStatusUI = updateIngestionStatusUI;
})();
