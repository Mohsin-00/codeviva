<?php
require "config.php";
require "functions.php";

requireOffice();

$sql = "SELECT c.*, r.name, r.room, DATEDIFF(NOW(), c.created_at) AS days
        FROM complaints c JOIN residents r ON r.id = c.resident_id WHERE c.status <> 'done'";
if (!empty($_GET["category"])) {
    $sql .= " AND c.category = '" . $_GET["category"] . "'";
}
$rows = $pdo->query($sql)->fetchAll();

$groups = ["urgent" => [], "soon" => [], "normal" => []];
foreach ($rows as $row) {
    $groups[urgency($row["category"], $row["days"])][] = $row;
}
include "views/office.html.php";
