import React from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, Legend } from 'recharts';

// BusinessMetricsChart - Fixed imports for outlined bars

const BusinessMetricsChart = ({ data }) => {
  const chartData = [
    { metric: 'Total', value: data.total_businesses, fill: '#6b7280' },
    { metric: 'Active', value: data.active_businesses, fill: '#10b981' },
    { metric: 'Paid', value: data.paid_businesses, fill: '#2563eb' }
  ];

  return (
    <div className="chart-widget" style={{ background: 'white', padding: '16px', borderRadius: '8px', height: '280px', width: '100%', minHeight: '280px' }}>
      <h3 style={{ fontSize: '14px', fontWeight: '600', marginBottom: '12px', color: '#374151' }}>Business Metrics</h3>
      <ResponsiveContainer width="100%" height={200} minWidth={250}>
        <BarChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e5e7eb" />
          <XAxis dataKey="metric" tick={{ fontSize: '11px' }} stroke="#6b7280" />
          <YAxis tick={{ fontSize: '11px' }} stroke="#6b7280" />
          <Tooltip formatter={(value) => [value, 'Businesses']} contentStyle={{ backgroundColor: 'rgba(255, 255, 255, 0.95)', border: '1px solid #e5e7eb', borderRadius: '6px', fontSize: '12px' }} />
          <Bar dataKey="value" radius={[4, 4, 0, 0]}>
            {chartData.map((entry, index) => (
              <Cell 
                key={`cell-${index}`} 
                fill={entry.fill} 
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export default BusinessMetricsChart;
