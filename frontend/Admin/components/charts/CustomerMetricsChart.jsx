import React from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';

const CustomerMetricsChart = ({ data }) => {
  const chartData = [
    { name: 'Active Users', value: data.active_users, color: '#10b981' },
    { name: 'Inactive Users', value: data.total_users - data.active_users, color: '#6b7280' }
  ];

  const uniqueCustomersPercentage = ((data.unique_customers / data.total_users) * 100).toFixed(1);

  return (
    <div className="chart-widget" style={{ background: 'white', padding: '16px', borderRadius: '8px', height: '280px', width: '100%', minHeight: '280px' }}>
      <h3 style={{ fontSize: '14px', fontWeight: '600', marginBottom: '12px', color: '#374151' }}>Customer Analytics</h3>
      <ResponsiveContainer width="100%" height={180} minWidth={250}>
        <PieChart>
          <Pie
            data={chartData}
            cx="50%"
            cy="50%"
            innerRadius={40}
            outerRadius={60}
            fill="transparent"
            paddingAngle={2}
            dataKey="value"
          >
            {chartData.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={entry.color} fillOpacity={0.8} stroke={entry.color} strokeWidth={1} />
            ))}
          </Pie>
          <Tooltip formatter={(value) => [value, 'Users']} />
        </PieChart>
      </ResponsiveContainer>
      <div style={{ textAlign: 'center', marginTop: '8px', fontSize: '11px' }}>
        <div style={{ marginBottom: '4px' }}>
          <span style={{ color: '#10b981', fontWeight: '600' }}>Active: {data.active_users}</span>
          <span style={{ margin: '0 12px' }}>|</span>
          <span style={{ color: '#6b7280', fontWeight: '600' }}>Inactive: {data.total_users - data.active_users}</span>
        </div>
        <div style={{ color: '#374151', fontSize: '10px' }}>
          Total Users: {data.total_users}
        </div>
      </div>
    </div>
  );
};

export default CustomerMetricsChart;
