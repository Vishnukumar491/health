const socket = io();
let hrChart, spo2Chart, tempChart, ecgChart;
let labels = [], hrData = [], spo2Data = [], tempData = [], ecgData = [];

function createChart(ctx, label, color) {
  return new Chart(ctx, {
    type: 'line',
    data: { labels: labels, datasets: [{ label, data: [], borderColor: color, tension: 0.2 }] },
    options: { scales: { y: { beginAtZero: true } } }
  });
}

async function initCharts() {
  const res = await fetch(`/api/data/${userId}`);
  const data = await res.json();
  data.forEach(d => {
    labels.push(d.timestamp);
    hrData.push(d.heart_rate);
    spo2Data.push(d.spo2);
    tempData.push(d.temperature);
    ecgData.push(d.ecg_value);
  });

  hrChart = createChart(document.getElementById('hrChart'), "Heart Rate", "red");
  spo2Chart = createChart(document.getElementById('spo2Chart'), "SpO₂", "blue");
  tempChart = createChart(document.getElementById('tempChart'), "Temperature", "orange");
  ecgChart = createChart(document.getElementById('ecgChart'), "ECG", "green");

  updateCharts();
}

function updateCharts() {
  hrChart.data.labels = spo2Chart.data.labels = tempChart.data.labels = ecgChart.data.labels = labels;
  hrChart.data.datasets[0].data = hrData;
  spo2Chart.data.datasets[0].data = spo2Data;
  tempChart.data.datasets[0].data = tempData;
  ecgChart.data.datasets[0].data = ecgData;
  hrChart.update(); spo2Chart.update(); tempChart.update(); ecgChart.update();
}

socket.on('update_chart', (d) => {
  if (d.user_id !== userId) return;
  labels.push(d.timestamp);
  hrData.push(d.heart_rate);
  spo2Data.push(d.spo2);
  tempData.push(d.temperature);
  ecgData.push(d.ecg);
  document.getElementById('riskAlert').textContent = `Risk Level: ${d.risk}`;
  updateCharts();
});

initCharts();
