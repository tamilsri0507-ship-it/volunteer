(function () {
    // Live dashboard metrics polling (every 8 seconds)
    const liveConfig = document.getElementById('dashboard-live-config');
    if (liveConfig) {
        const apiUrl = liveConfig.dataset.apiUrl;
        const lastUpdatedEl = document.getElementById('dash-last-updated');
        const badgeEl = document.getElementById('dash-conn-badge');
        const unreadBadgeEls = document.querySelectorAll('.js-unread-count');
        const openShiftsEl = document.getElementById('dash-open-shifts');
        const regCountEl = document.getElementById('dash-my-registered');
        const upcomingCountEl = document.getElementById('dash-upcoming-shifts');

        async function refreshDashboard() {
            try {
                const res = await fetch(apiUrl, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
                if (!res.ok) throw new Error('Failed');
                const data = await res.json();
                if (data.ok) {
                    if (lastUpdatedEl) lastUpdatedEl.textContent = data.server_time;
                    if (openShiftsEl && data.open_shifts_count !== undefined) {
                        openShiftsEl.textContent = data.open_shifts_count;
                    }
                    if (regCountEl && data.my_registered_count !== undefined) {
                        regCountEl.textContent = data.my_registered_count;
                    }
                    if (upcomingCountEl && data.upcoming_shifts_count !== undefined) {
                        upcomingCountEl.textContent = data.upcoming_shifts_count;
                    }
                    unreadBadgeEls.forEach((el) => {
                        el.textContent = data.unread_notifications;
                        el.classList.toggle('d-none', data.unread_notifications === 0);
                    });
                    if (badgeEl) {
                        badgeEl.className = 'small fw-semibold text-success d-inline-flex align-items-center gap-2';
                        badgeEl.innerHTML = '<span class="vc-live-dot"></span> Online';
                    }
                }
            } catch (err) {
                if (badgeEl) {
                    badgeEl.className = 'small fw-semibold text-warning d-inline-flex align-items-center gap-2';
                    badgeEl.innerHTML = '<span class="vc-live-dot offline"></span> Reconnecting...';
                }
            }
        }

        setInterval(refreshDashboard, 8000);
    }

    // Admin Dashboard Charts (Chart.js) in Purple & Lavender Palette
    const zoneDataEl = document.getElementById('zone-chart-data');
    const attendanceDataEl = document.getElementById('attendance-chart-data');

    if (typeof Chart !== 'undefined' && zoneDataEl) {
        const zoneData = JSON.parse(zoneDataEl.textContent);
        const zoneCtx = document.getElementById('zoneCapacityChart');
        if (zoneCtx) {
            new Chart(zoneCtx, {
                type: 'bar',
                data: {
                    labels: zoneData.labels,
                    datasets: [
                        {
                            label: 'Shifts',
                            data: zoneData.shifts,
                            backgroundColor: '#21145C',
                            borderRadius: 6,
                        },
                        {
                            label: 'Active Signups',
                            data: zoneData.signups,
                            backgroundColor: '#6129D9',
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    plugins: { legend: { position: 'bottom' } },
                    scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
                },
            });
        }
    }

    if (typeof Chart !== 'undefined' && attendanceDataEl) {
        const attData = JSON.parse(attendanceDataEl.textContent);
        const attCtx = document.getElementById('attendanceOverviewChart');
        if (attCtx) {
            new Chart(attCtx, {
                type: 'doughnut',
                data: {
                    labels: attData.labels,
                    datasets: [
                        {
                            data: attData.values,
                            backgroundColor: ['#16A34A', '#21145C', '#6129D9', '#8B5CF6', '#C4B5FD', '#EC4899'],
                            borderWidth: 2,
                            borderColor: '#FFFFFF',
                        },
                    ],
                },
                options: {
                    responsive: true,
                    cutout: '64%',
                    plugins: { legend: { position: 'bottom' } },
                },
            });
        }
    }

    // Volunteer Impact Analytics Charts
    const impactEventEl = document.getElementById('impact-event-hours-data');
    const impactAttEl = document.getElementById('impact-attendance-data');
    const impactZoneEl = document.getElementById('impact-zone-hours-data');

    if (typeof Chart !== 'undefined' && impactEventEl) {
        const d = JSON.parse(impactEventEl.textContent);
        const ctx = document.getElementById('impactEventHoursChart');
        if (ctx) {
            new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: d.labels,
                    datasets: [{
                        label: 'Verified Hours',
                        data: d.values,
                        backgroundColor: '#6129D9',
                        borderRadius: 8,
                    }],
                },
                options: {
                    responsive: true,
                    plugins: { legend: { display: false } },
                    scales: { y: { beginAtZero: true } },
                },
            });
        }
    }

    if (typeof Chart !== 'undefined' && impactAttEl) {
        const d = JSON.parse(impactAttEl.textContent);
        const ctx = document.getElementById('impactAttendanceChart');
        if (ctx) {
            new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: d.labels,
                    datasets: [{
                        data: d.values,
                        backgroundColor: ['#16A34A', '#21145C', '#6129D9', '#8B5CF6', '#C4B5FD', '#EC4899'],
                        borderWidth: 2,
                        borderColor: '#FFFFFF',
                    }],
                },
                options: {
                    responsive: true,
                    cutout: '62%',
                    plugins: { legend: { position: 'bottom' } },
                },
            });
        }
    }

    if (typeof Chart !== 'undefined' && impactZoneEl) {
        const d = JSON.parse(impactZoneEl.textContent);
        const ctx = document.getElementById('impactZoneHoursChart');
        if (ctx) {
            new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: d.labels,
                    datasets: [{
                        label: 'Hours by Zone',
                        data: d.values,
                        backgroundColor: '#8B5CF6',
                        borderRadius: 8,
                    }],
                },
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    plugins: { legend: { display: false } },
                    scales: { x: { beginAtZero: true } },
                },
            });
        }
    }
})();
