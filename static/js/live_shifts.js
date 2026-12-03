(function () {
    const configEl = document.getElementById('live-shifts-config');
    if (!configEl) return;

    const apiUrl = configEl.dataset.apiUrl;
    const isAuthenticated = configEl.dataset.authenticated === 'true';
    const loginUrl = configEl.dataset.loginUrl;
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || getCookie('csrftoken');

    const gridEl = document.getElementById('shifts-grid');
    const lastUpdatedEl = document.getElementById('live-last-updated');
    const connBadgeEl = document.getElementById('live-connection-badge');
    const connDotEl = document.getElementById('live-connection-dot');
    const connTextEl = document.getElementById('live-connection-text');
    const totalCountEl = document.getElementById('live-total-count');
    const openCountEl = document.getElementById('live-open-count');
    const fullCountEl = document.getElementById('live-full-count');
    const filterForm = document.getElementById('shift-filter-form');
    const refreshBtn = document.getElementById('live-refresh-btn');

    function getCookie(name) {
        const value = `; ${document.cookie}`;
        const parts = value.split(`; ${name}=`);
        if (parts.length === 2) return parts.pop().split(';').shift();
        return '';
    }

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str ?? '';
        return div.innerHTML;
    }

    function setConnectionStatus(online) {
        if (!connBadgeEl || !connDotEl || !connTextEl) return;
        if (online) {
            connDotEl.classList.remove('offline');
            connBadgeEl.classList.remove('bg-warning-soft', 'text-warning');
            connBadgeEl.classList.add('bg-success-soft', 'text-success');
            connTextEl.textContent = 'Live • Connected';
        } else {
            connDotEl.classList.add('offline');
            connBadgeEl.classList.remove('bg-success-soft', 'text-success');
            connBadgeEl.classList.add('bg-warning-soft', 'text-warning');
            connTextEl.textContent = 'Reconnecting...';
        }
    }

    function showToast(message, type) {
        const container = document.getElementById('live-toast-area');
        if (!container) return;
        const alertClass = type === 'error' ? 'alert-danger' : 'alert-success';
        const wrapper = document.createElement('div');
        wrapper.className = `alert ${alertClass} alert-dismissible fade show shadow-sm`;
        wrapper.setAttribute('role', 'alert');
        wrapper.innerHTML = `${escapeHtml(message)}<button type="button" class="btn-close" data-bs-dismiss="alert"></button>`;
        container.prepend(wrapper);
        setTimeout(() => {
            wrapper.remove();
        }, 5000);
    }

    function statusBadgeHtml(shift) {
        if (shift.status === 'OPEN') {
            if (shift.is_almost_full) {
                return '<span class="badge bg-warning-soft text-warning">Almost Full</span>';
            }
            return '<span class="badge bg-success-soft text-success">Open</span>';
        }
        if (shift.status === 'FULL') {
            return '<span class="badge bg-danger-soft text-danger">Full</span>';
        }
        if (shift.status === 'IN_PROGRESS') {
            return '<span class="badge bg-sky-soft text-primary">In Progress</span>';
        }
        if (shift.status === 'COMPLETED') {
            return '<span class="badge bg-navy-soft text-dark">Completed</span>';
        }
        return `<span class="badge bg-secondary">${escapeHtml(shift.status_display)}</span>`;
    }

    function progressBarClass(shift) {
        if (shift.is_full) return 'bg-danger';
        if (shift.is_almost_full) return 'bg-warning';
        return 'bg-primary';
    }

    function actionButtonHtml(shift) {
        if (!isAuthenticated) {
            return `<a href="${loginUrl}?next=${encodeURIComponent(shift.detail_url)}" class="btn btn-sm btn-primary">Sign In to Join</a>`;
        }
        if (shift.is_registered) {
            if (shift.status === 'COMPLETED') {
                return '<span class="badge bg-success-soft text-success px-3 py-2">Registered</span>';
            }
            return `<button type="button" class="btn btn-sm btn-outline-danger js-shift-action" data-action="withdraw" data-url="${shift.withdraw_url}">Withdraw</button>`;
        }
        if (shift.status === 'OPEN' && !shift.is_full) {
            return `<button type="button" class="btn btn-sm btn-primary js-shift-action" data-action="register" data-url="${shift.register_url}">Register Now</button>`;
        }
        return `<button type="button" class="btn btn-sm btn-secondary" disabled>${shift.is_full ? 'Shift Full' : escapeHtml(shift.status_display)}</button>`;
    }

    function renderShifts(shifts) {
        if (!gridEl) return;
        if (!shifts.length) {
            gridEl.innerHTML = `
                <div class="col-12">
                    <div class="vc-card p-5 text-center">
                        <i class="bi bi-calendar-x fs-1 text-muted mb-2 d-block"></i>
                        <h5 class="fw-bold mb-1">No matching shifts found</h5>
                        <p class="text-muted mb-0">Try adjusting your search or filter criteria.</p>
                    </div>
                </div>`;
            return;
        }

        gridEl.innerHTML = shifts.map((shift) => `
            <div class="col-md-6 col-xl-4">
                <div class="vc-card vc-card-hover p-4 h-100 d-flex flex-column">
                    <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
                        <span class="badge bg-sky-soft text-primary">${escapeHtml(shift.zone_name)}</span>
                        <div class="d-flex align-items-center gap-1">
                            ${shift.is_registered ? '<span class="badge bg-navy-soft text-primary"><i class="bi bi-check-circle-fill me-1"></i>Joined</span>' : ''}
                            ${statusBadgeHtml(shift)}
                        </div>
                    </div>
                    <h5 class="fw-bold mb-1">
                        <a href="${shift.detail_url}" class="text-decoration-none text-dark">${escapeHtml(shift.title)}</a>
                    </h5>
                    <p class="text-muted small mb-3">${escapeHtml(shift.event_title)}</p>

                    <div class="small text-secondary mb-3">
                        <div class="mb-1"><i class="bi bi-calendar-event me-2 text-primary"></i>${escapeHtml(shift.date_display)}</div>
                        <div><i class="bi bi-clock me-2 text-primary"></i>${escapeHtml(shift.start_time)} – ${escapeHtml(shift.end_time)}</div>
                    </div>

                    <div class="mt-auto">
                        <div class="d-flex justify-content-between small fw-semibold mb-1">
                            <span>Available Slots</span>
                            <span>${shift.available_slots} / ${shift.max_capacity} open</span>
                        </div>
                        <div class="progress mb-3">
                            <div class="progress-bar ${progressBarClass(shift)}" role="progressbar" style="width: ${shift.capacity_percentage}%" aria-valuenow="${shift.capacity_percentage}" aria-valuemin="0" aria-valuemax="100"></div>
                        </div>
                        <div class="d-flex justify-content-between align-items-center gap-2">
                            <a href="${shift.detail_url}" class="btn btn-sm btn-outline-navy">Details</a>
                            ${actionButtonHtml(shift)}
                        </div>
                    </div>
                </div>
            </div>
        `).join('');
    }

    function currentQueryString() {
        if (!filterForm) return window.location.search;
        const formData = new FormData(filterForm);
        const params = new URLSearchParams();
        for (const [key, val] of formData.entries()) {
            if (val) params.set(key, val);
        }
        const qs = params.toString();
        return qs ? `?${qs}` : '';
    }

    async function pollShifts() {
        try {
            const response = await fetch(`${apiUrl}${currentQueryString()}`, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });
            if (!response.ok) throw new Error('Network error');
            const data = await response.json();
            if (data.ok) {
                renderShifts(data.shifts);
                if (lastUpdatedEl) lastUpdatedEl.textContent = data.server_time;
                if (totalCountEl) totalCountEl.textContent = data.total_count;
                if (openCountEl) openCountEl.textContent = data.open_count;
                if (fullCountEl) fullCountEl.textContent = data.full_count;
                setConnectionStatus(true);
            }
        } catch (err) {
            setConnectionStatus(false);
        }
    }

    if (gridEl) {
        gridEl.addEventListener('click', async function (event) {
            const btn = event.target.closest('.js-shift-action');
            if (!btn) return;
            const url = btn.dataset.url;
            btn.disabled = true;
            try {
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                });
                const data = await response.json();
                if (response.ok && data.ok) {
                    showToast(data.message, 'success');
                } else {
                    showToast(data.error || 'Could not update shift registration.', 'error');
                }
            } catch (err) {
                showToast('Connection error while updating shift.', 'error');
            } finally {
                await pollShifts();
            }
        });
    }

    if (refreshBtn) {
        refreshBtn.addEventListener('click', pollShifts);
    }

    setInterval(pollShifts, 5000);
})();
