import React from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  ArcElement,
  BarElement,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import { Bar, Pie, Line } from 'react-chartjs-2';

ChartJS.register(
  CategoryScale,
  LinearScale,
  ArcElement,
  BarElement,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend
);

function isNumeric(val) {
  if (val === null || val === undefined) return false;
  const n = Number(val);
  return Number.isFinite(n);
}

function colorFor(i) {
  return `hsl(${(i * 47) % 360}, 70%, 60%)`;
}

export default function ChartView({ dataRows = [], chartTypeOverride = 'auto' }) {
  if (!Array.isArray(dataRows) || dataRows.length === 0) return null;
  const headers = Object.keys(dataRows[0] || {});
  if (headers.length === 0) return null;

  // Analyze columns
  const colStats = headers.map((h) => {
    const values = dataRows.map((r) => r[h]);
    const numCount = values.reduce((acc, v) => acc + (isNumeric(v) ? 1 : 0), 0);
    const nonNumCount = values.length - numCount;
    return { header: h, numCount, nonNumCount, values };
  });

  // Determine categorical + numeric columns
  const catCol = colStats.find((c) => c.nonNumCount >= c.numCount);
  const numCol = colStats.find((c) => c.numCount > 0);

  const override = (chartTypeOverride || 'auto').toLowerCase();

  if (override === 'pie' && catCol && numCol) {
    const labels = catCol.values.map((v) => String(v));
    const data = numCol.values.map((v) => Number(v) || 0);
    return (
      <Pie
        data={{
          labels,
          datasets: [{
            label: numCol.header,
            data,
            backgroundColor: labels.map((_, i) => colorFor(i)),
          }],
        }}
      />
    );
  }

  if (override === 'bar' && catCol && numCol) {
    const labels = catCol.values.map((v) => String(v));
    const data = numCol.values.map((v) => Number(v) || 0);
    return (
      <Bar
        data={{
          labels,
          datasets: [{
            label: numCol.header,
            data,
            backgroundColor: labels.map((_, i) => colorFor(i)),
          }],
        }}
        options={{
          plugins: { legend: { display: true } },
        }}
      />
    );
  }

  if (override === 'line') {
    const anyNum = numCol || colStats.find((c) => c.numCount > 0);
    if (anyNum) {
      const labels = dataRows.map((_, i) => String(i + 1));
      const data = anyNum.values.map((v) => Number(v) || 0);
      return (
        <Line
          data={{
            labels,
            datasets: [{ label: anyNum.header, data, borderColor: colorFor(0) }],
          }}
        />
      );
    }
  }

  // Auto detection
  if (catCol && numCol) {
    const labels = catCol.values.map((v) => String(v));
    const data = numCol.values.map((v) => Number(v) || 0);
    const uniqueCats = Array.from(new Set(labels));
    if (uniqueCats.length <= 10) {
      return (
        <Pie
          data={{
            labels,
            datasets: [{
              label: numCol.header,
              data,
              backgroundColor: labels.map((_, i) => colorFor(i)),
            }],
          }}
        />
      );
    }
    return (
      <Bar
        data={{
          labels,
          datasets: [{
            label: numCol.header,
            data,
            backgroundColor: labels.map((_, i) => colorFor(i)),
          }],
        }}
      />
    );
  }

  // Only numeric column -> line chart over index
  const onlyNum = colStats.find((c) => c.numCount === dataRows.length);
  if (onlyNum) {
    const labels = dataRows.map((_, i) => String(i + 1));
    const data = onlyNum.values.map((v) => Number(v) || 0);
    return (
      <Line
        data={{ labels, datasets: [{ label: onlyNum.header, data, borderColor: colorFor(0) }] }}
      />
    );
  }

  return null;
}
